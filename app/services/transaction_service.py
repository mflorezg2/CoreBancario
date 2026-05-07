from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.enums import EntryDirection, TransactionStatus, TransactionType
from app.core.exceptions import RuleViolationError
from app.models.account import Account
from app.models.transaction import Transaction
from app.repositories.account_repository import get_account_by_number, update_balance
from app.repositories.transaction_repository import (
    create_entry,
    create_transaction,
    get_by_reference,
    mark_posted,
    mark_rejected,
)
from app.services.transaction_rules import (
    ensure_idempotency,
    validate_account_active,
    validate_balance,
    validate_common_amount,
    validate_currency,
    validate_daily_limits,
)


def _lock_account(db: Session, account: Account) -> Account:
    stmt = select(Account).options(selectinload(Account.customer)).where(Account.account_id == account.account_id).with_for_update()
    return db.execute(stmt).scalar_one()


def _apply_debit(db: Session, account: Account, amount: Decimal, transaction_id) -> None:
    balance_before = account.balance
    new_balance = balance_before - amount
    update_balance(db, account, new_balance)
    create_entry(
        db,
        transaction_id=transaction_id,
        account_id=account.account_id,
        direction=EntryDirection.DEBIT,
        amount=amount,
        balance_before=balance_before,
        balance_after=new_balance,
    )


def _apply_credit(db: Session, account: Account, amount: Decimal, transaction_id) -> None:
    balance_before = account.balance
    new_balance = balance_before + amount
    update_balance(db, account, new_balance)
    create_entry(
        db,
        transaction_id=transaction_id,
        account_id=account.account_id,
        direction=EntryDirection.CREDIT,
        amount=amount,
        balance_before=balance_before,
        balance_after=new_balance,
    )


def process_deposit(db: Session, *, account_number: str, amount: Decimal, currency: str, reference: str) -> str:
    existing = ensure_idempotency(db, reference)
    if existing is not None:
        return existing.transaction_id

    account = get_account_by_number(db, account_number)
    txn = create_transaction(
        db,
        type=TransactionType.DEPOSIT,
        amount=amount,
        currency=currency,
        reference=reference,
        source_account_id=None,
        destination_account_id=account.account_id if account else None,
    )

    if account is None:
        mark_rejected(db, txn, reason="Cuenta destino no encontrada")
        raise RuleViolationError("DEPOSIT_001", "Cuenta destino no encontrada")

    try:
        validate_common_amount(amount)
        validate_currency(account, currency)
        validate_account_active(account, allow_credit=True)
        account_locked = _lock_account(db, account)
        _apply_credit(db, account_locked, amount, txn.transaction_id)
    except RuleViolationError as exc:
        mark_rejected(db, txn, reason=str(exc))
        raise
    except Exception as exc:  # pragma: no cover
        mark_rejected(db, txn, reason=str(exc))
        raise
    else:
        mark_posted(db, txn)
        return txn.transaction_id


def process_withdrawal(db: Session, *, account_number: str, amount: Decimal, currency: str, reference: str, now: Optional[datetime] = None) -> str:
    now = now or datetime.utcnow()
    existing = ensure_idempotency(db, reference)
    if existing is not None:
        return existing.transaction_id

    account = get_account_by_number(db, account_number)
    txn = create_transaction(
        db,
        type=TransactionType.WITHDRAWAL,
        amount=amount,
        currency=currency,
        reference=reference,
        source_account_id=account.account_id if account else None,
        destination_account_id=None,
    )

    if account is None:
        mark_rejected(db, txn, reason="Cuenta origen no encontrada")
        raise RuleViolationError("WITHDRAW_001", "Cuenta origen no encontrada")

    try:
        validate_common_amount(amount)
        validate_currency(account, currency)
        validate_account_active(account, allow_credit=False)
        validate_balance(account, amount)
        validate_daily_limits(db, account, amount=amount, txn_type=TransactionType.WITHDRAWAL, now=now)

        account_locked = _lock_account(db, account)
        validate_balance(account_locked, amount)
        _apply_debit(db, account_locked, amount, txn.transaction_id)
    except RuleViolationError as exc:
        mark_rejected(db, txn, reason=str(exc))
        raise
    except Exception as exc:  # pragma: no cover
        mark_rejected(db, txn, reason=str(exc))
        raise
    else:
        mark_posted(db, txn)
        return txn.transaction_id


def process_transfer(
    db: Session,
    *,
    source_account_number: str,
    destination_account_number: str,
    amount: Decimal,
    currency: str,
    reference: str,
    now: Optional[datetime] = None,
) -> str:
    now = now or datetime.utcnow()
    existing = get_by_reference(db, reference)
    if existing is not None:
        return existing.transaction_id

    source = get_account_by_number(db, source_account_number)
    destination = get_account_by_number(db, destination_account_number)
    txn = create_transaction(
        db,
        type=TransactionType.TRANSFER,
        amount=amount,
        currency=currency,
        reference=reference,
        source_account_id=source.account_id if source else None,
        destination_account_id=destination.account_id if destination else None,
    )

    if source is None:
        mark_rejected(db, txn, reason="Cuenta origen no encontrada")
        raise RuleViolationError("TRANSFER_001", "Cuenta origen no encontrada")
    if destination is None:
        mark_rejected(db, txn, reason="Cuenta destino no encontrada")
        raise RuleViolationError("TRANSFER_002", "Cuenta destino no encontrada")

    try:
        validate_common_amount(amount)
        validate_currency(source, currency)
        validate_currency(destination, currency)
        validate_account_active(source, allow_credit=False)
        validate_account_active(destination, allow_credit=True)
        validate_balance(source, amount)
        validate_daily_limits(db, source, amount=amount, txn_type=TransactionType.TRANSFER, now=now)

        source_locked = _lock_account(db, source)
        destination_locked = _lock_account(db, destination)
        validate_balance(source_locked, amount)
        _apply_debit(db, source_locked, amount, txn.transaction_id)
        _apply_credit(db, destination_locked, amount, txn.transaction_id)
    except RuleViolationError as exc:
        mark_rejected(db, txn, reason=str(exc))
        raise
    except Exception as exc:  # pragma: no cover
        mark_rejected(db, txn, reason=str(exc))
        raise
    else:
        mark_posted(db, txn)
        return txn.transaction_id


def reject_transaction(db: Session, txn_id, reason: str) -> None:
    txn = db.get(Transaction, txn_id)
    if txn is None:
        return
    mark_rejected(db, txn, reason)
