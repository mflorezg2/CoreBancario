from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from app.core.enums import EntryDirection


class TransactionEntryResponse(BaseModel):
    entry_id: UUID
    account_id: UUID
    direction: EntryDirection
    amount: Decimal
    balance_before: Decimal
    balance_after: Decimal

    class Config:
        from_attributes = True