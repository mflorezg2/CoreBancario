import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Column, DateTime, Enum, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.enums import TransactionStatus, TransactionType
from app.db.base import Base


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("reference", name="uq_transaction_reference"),
    )

    transaction_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    type = Column(Enum(TransactionType, name="transactiontype"), nullable=False, default=TransactionType.DEPOSIT)
    status = Column(Enum(TransactionStatus, name="transactionstatus"), nullable=False, default=TransactionStatus.REQUESTED)
    amount = Column(Numeric(18, 2), nullable=False, default=Decimal("0"))
    currency = Column(String(3), nullable=False)
    reference = Column(String(64), nullable=False)
    requested_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    posted_at = Column(DateTime, nullable=True)
    reason = Column(String(255), nullable=True)
    source_account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.account_id"), nullable=True)
    destination_account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.account_id"), nullable=True)
    tx_hash = Column(String(66), nullable=True, index=True)

    entries = relationship("TransactionEntry", back_populates="transaction")