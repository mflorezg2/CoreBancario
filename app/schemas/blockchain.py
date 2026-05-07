from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class BlockchainTxRequest(BaseModel):
    account_number: str = Field(..., max_length=34)
    amount: Decimal = Field(..., gt=Decimal("0"))
    currency: str = Field(..., max_length=3)
    reference: str = Field(..., max_length=64)


class AdminMintRequest(BaseModel):
    wallet_address: str = Field(..., max_length=42)
    amount: Decimal = Field(..., gt=Decimal("0"))


class AdminBurnRequest(BaseModel):
    wallet_address: str = Field(..., max_length=42)
    amount: Decimal = Field(..., gt=Decimal("0"))


class BlockchainTxResponse(BaseModel):
    transaction_id: UUID
    reference: str
    amount: Decimal
    tx_hash: str
    block_number: int
    status: str
    onchain_balance: Decimal


class AdminTxResponse(BaseModel):
    tx_hash: str
    block_number: int
    wallet_address: str
    amount: Decimal
    operation: str


class BalanceResponse(BaseModel):
    customer_id: UUID
    wallet_address: Optional[str]
    fiat_balance: Decimal
    onchain_balance_db: Decimal
    onchain_balance_live: Optional[Decimal] = None
    accounts: list[dict]


class WalletUpdateRequest(BaseModel):
    wallet_address: str = Field(..., max_length=42)
