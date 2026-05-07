from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.orm import Session

from app.core.enums import EntryDirection, TransactionStatus, TransactionType
from app.models.transaction import Transaction
from app.models.transaction_entry import TransactionEntry


def get_by_reference(db: Session, reference: str) -> Optional[Transaction]:
    stmt = select(Transaction).options(selectinload(Transaction.entries)).where(Transaction.reference == reference)
    return db.execute(stmt).scalar_one_or_none()


def create_transaction(
    db: Session,
    *,
    type: TransactionType,
    amount: Decimal,
    currency: str,
    reference: str,
    source_account_id: Optional[UUID],
    destination_account_id: Optional[UUID],
) -> Transaction:
    txn = Transaction(
        type=type,
        amount=amount,
        currency=currency,
        reference=reference,
        source_account_id=source_account_id,
        destination_account_id=destination_account_id,
    )
    db.add(txn)
    db.flush()
    return txn


def mark_posted(db: Session, txn: Transaction) -> None:
    txn.status = TransactionStatus.POSTED
    txn.posted_at = datetime.utcnow()
    db.add(txn)


def mark_rejected(db: Session, txn: Transaction, reason: str) -> None:
    txn.status = TransactionStatus.REJECTED
    txn.reason = reason
    txn.posted_at = datetime.utcnow()
    db.add(txn)


def create_entry(
    db: Session,
    *,
    transaction_id: UUID,
    account_id: UUID,
    direction: EntryDirection,
    amount: Decimal,
    balance_before: Decimal,
    balance_after: Decimal,
) -> TransactionEntry:
    entry = TransactionEntry(
        transaction_id=transaction_id,
        account_id=account_id,
        direction=direction,
        amount=amount,
        balance_before=balance_before,
        balance_after=balance_after,
    )
    db.add(entry)
    return entry