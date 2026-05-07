from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_serializer

from app.core.enums import TransactionStatus, TransactionType
from app.schemas.datetime_utils import to_local_datetime
from app.schemas.transaction_entry import TransactionEntryResponse


class TransactionBase(BaseModel):
    amount: Decimal = Field(..., gt=Decimal("0"))
    currency: str = Field(..., max_length=3)
    reference: str = Field(..., max_length=64)


class DepositRequest(TransactionBase):
    account_number: str = Field(..., max_length=34)


class WithdrawRequest(TransactionBase):
    account_number: str = Field(..., max_length=34)


class TransferRequest(TransactionBase):
    source_account_number: str = Field(..., max_length=34)
    destination_account_number: str = Field(..., max_length=34)


class TransactionResponse(BaseModel):
    transaction_id: UUID
    type: TransactionType
    status: TransactionStatus
    amount: Decimal
    currency: str
    reference: str
    requested_at: datetime
    posted_at: Optional[datetime]
    reason: Optional[str]
    source_account_id: Optional[UUID]
    destination_account_id: Optional[UUID]
    entries: list[TransactionEntryResponse] = []

    @field_serializer("requested_at", "posted_at")
    def serialize_datetimes(self, value: datetime | None) -> datetime | None:
        return to_local_datetime(value)

    class Config:
        from_attributes = True