from decimal import Decimal
from typing import Iterable
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload

from app.core.enums import AccountStatus, TransactionStatus, TransactionType
from app.models.account import Account
from app.models.transaction import Transaction
from app.models.transaction_entry import TransactionEntry


def create_account(db: Session, *, customer_id: UUID, account_number: str, currency: str) -> Account:
    account = Account(customer_id=customer_id, account_number=account_number, currency=currency)
    db.add(account)
    db.flush()
    return account


def get_account_by_number(db: Session, account_number: str) -> Account | None:
    stmt = select(Account).options(selectinload(Account.customer)).where(Account.account_number == account_number)
    return db.execute(stmt).scalar_one_or_none()


def update_balance(db: Session, account: Account, new_balance: Decimal) -> None:
    account.balance = new_balance
    db.add(account)


def update_account_status(db: Session, account: Account, new_status: AccountStatus) -> None:
    account.status = new_status
    db.add(account)


def list_entries_for_date(db: Session, account_id: UUID, day_start, day_end) -> Iterable[TransactionEntry]:
    stmt = select(TransactionEntry).join(Transaction).where(
        TransactionEntry.account_id == account_id,
        Transaction.requested_at >= day_start,
        Transaction.requested_at < day_end,
    ).order_by(Transaction.requested_at)
    return db.execute(stmt).scalars().all()


def aggregate_daily_amount(db: Session, account_id: UUID, day_start, day_end, transaction_types: list[TransactionType]) -> Decimal:
    stmt = (
        select(func.coalesce(func.sum(Transaction.amount), 0))
        .where(
            Transaction.source_account_id == account_id,
            Transaction.type.in_(transaction_types),
            Transaction.status == TransactionStatus.POSTED,
            Transaction.requested_at >= day_start,
            Transaction.requested_at < day_end,
        )
    )
    return Decimal(db.execute(stmt).scalar_one())


def aggregate_daily_count(db: Session, account_id: UUID, day_start, day_end, transaction_types: list[TransactionType]) -> int:
    stmt = (
        select(func.count())
        .where(
            Transaction.source_account_id == account_id,
            Transaction.type.in_(transaction_types),
            Transaction.status == TransactionStatus.POSTED,
            Transaction.requested_at >= day_start,
            Transaction.requested_at < day_end,
        )
    )
    return int(db.execute(stmt).scalar_one())