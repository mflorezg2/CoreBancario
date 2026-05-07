import uuid
from decimal import Decimal

from sqlalchemy import Column, Enum, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.enums import EntryDirection
from app.db.base import Base


class TransactionEntry(Base):
    __tablename__ = "transaction_entries"

    entry_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    transaction_id = Column(UUID(as_uuid=True), ForeignKey("transactions.transaction_id", ondelete="CASCADE"), nullable=False)
    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.account_id"), nullable=False)
    direction = Column(Enum(EntryDirection, name="entrydirection"), nullable=False, default=EntryDirection.CREDIT)
    amount = Column(Numeric(18, 2), nullable=False, default=Decimal("0"))
    balance_before = Column(Numeric(18, 2), nullable=False, default=Decimal("0"))
    balance_after = Column(Numeric(18, 2), nullable=False, default=Decimal("0"))

    transaction = relationship("Transaction", back_populates="entries")
    account = relationship("Account", back_populates="transactions")