import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Enum, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.enums import CustomerStatus
from app.db.base import Base


class Customer(Base):
    __tablename__ = "customers"

    customer_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name = Column(String(255), nullable=False)
    document_number = Column(String(50), nullable=False, unique=True)
    status = Column(Enum(CustomerStatus, name="customerstatus"), nullable=False, default=CustomerStatus.ACTIVE)
    wallet_address = Column(String(42), nullable=True, unique=True)
    phone_number = Column(String(20), nullable=True, unique=True, index=True)
    whatsapp_pin_hash = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    accounts = relationship("Account", back_populates="customer")