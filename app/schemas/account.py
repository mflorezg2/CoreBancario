from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_serializer

from app.core.enums import AccountStatus
from app.schemas.datetime_utils import to_local_datetime_required


class AccountCreate(BaseModel):
    customer_id: UUID
    currency: str = Field(default="COP", max_length=3)


class AccountStatusUpdate(BaseModel):
    status: AccountStatus


class AccountResponse(BaseModel):
    account_id: UUID
    account_number: str
    currency: str
    status: AccountStatus
    balance: Decimal
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> datetime:
        return to_local_datetime_required(value)

    class Config:
        from_attributes = True