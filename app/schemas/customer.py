from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_serializer

from app.core.enums import CustomerStatus
from app.schemas.datetime_utils import to_local_datetime_required


class CustomerCreate(BaseModel):
    full_name: str = Field(..., max_length=255)
    document_number: str = Field(..., max_length=50)
    wallet_address: Optional[str] = Field(default=None, max_length=42)


class CustomerResponse(BaseModel):
    customer_id: UUID
    full_name: str
    document_number: str
    status: CustomerStatus
    wallet_address: Optional[str]
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> datetime:
        return to_local_datetime_required(value)

    class Config:
        from_attributes = True