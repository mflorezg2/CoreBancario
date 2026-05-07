from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, String

from app.db.base import Base


class ListenerState(Base):
    __tablename__ = "listener_state"

    name = Column(String(64), primary_key=True)
    last_block = Column(BigInteger, nullable=False, default=0)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
