import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Column, DateTime, Enum, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.enums import AccountStatus
from app.db.base import Base


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("account_number", name="uq_account_account_number"),
        CheckConstraint("balance >= 0", name="ck_account_balance_non_negative"),
    )

    account_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.customer_id"), nullable=False, index=True)
    account_number = Column(String(34), nullable=False)
    currency = Column(String(3), nullable=False, default="COP")
    status = Column(Enum(AccountStatus, name="accountstatus"), nullable=False, default=AccountStatus.ACTIVE)
    balance = Column(Numeric(18, 2), nullable=False, default=Decimal("0"))
    onchain_balance = Column(Numeric(36, 18), nullable=False, default=Decimal("0"))
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    customer = relationship("Customer", back_populates="accounts")
    transactions = relationship("TransactionEntry", back_populates="account")