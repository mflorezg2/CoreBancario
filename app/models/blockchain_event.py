import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Column, DateTime, Enum, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID

from app.core.enums import BlockchainEventType
from app.db.base import Base


class BlockchainEvent(Base):
    __tablename__ = "blockchain_events"
    __table_args__ = (
        UniqueConstraint("tx_hash", "log_index", name="uq_blockchain_event_tx_log"),
    )

    event_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type = Column(Enum(BlockchainEventType, name="blockchaineventtype"), nullable=False)
    tx_hash = Column(String(66), nullable=False)
    log_index = Column(Integer, nullable=False)
    block_number = Column(BigInteger, nullable=False, index=True)
    from_address = Column(String(42), nullable=True, index=True)
    to_address = Column(String(42), nullable=True, index=True)
    amount = Column(Numeric(36, 18), nullable=False, default=Decimal("0"))
    processed_at = Column(DateTime, nullable=False, default=datetime.utcnow)
