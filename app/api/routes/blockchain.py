from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.blockchain.exceptions import BlockchainError, InvalidAddress
from app.core.exceptions import RuleViolationError
from app.schemas.blockchain import (
    AdminBurnRequest,
    AdminMintRequest,
    AdminTxResponse,
    BalanceResponse,
    BlockchainTxRequest,
    BlockchainTxResponse,
    WalletUpdateRequest,
)
from app.services.onchain_service import (
    admin_burn,
    admin_mint,
    get_customer_balance,
    process_onchain_deposit,
    process_onchain_withdrawal,
    set_customer_wallet,
)

router = APIRouter(prefix="/blockchain", tags=["blockchain"])


@router.post("/deposit", response_model=BlockchainTxResponse, status_code=status.HTTP_202_ACCEPTED)
def blockchain_deposit(payload: BlockchainTxRequest, db: Session = Depends(get_db_session)) -> BlockchainTxResponse:
    try:
        result = process_onchain_deposit(
            db,
            account_number=payload.account_number,
            amount=payload.amount,
            currency=payload.currency,
            reference=payload.reference,
        )
        db.commit()
    except RuleViolationError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvalidAddress as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except BlockchainError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return BlockchainTxResponse(**result)


@router.post("/withdraw", response_model=BlockchainTxResponse, status_code=status.HTTP_202_ACCEPTED)
def blockchain_withdraw(payload: BlockchainTxRequest, db: Session = Depends(get_db_session)) -> BlockchainTxResponse:
    try:
        result = process_onchain_withdrawal(
            db,
            account_number=payload.account_number,
            amount=payload.amount,
            currency=payload.currency,
            reference=payload.reference,
        )
        db.commit()
    except RuleViolationError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvalidAddress as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except BlockchainError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return BlockchainTxResponse(**result)


@router.post("/mint", response_model=AdminTxResponse)
def admin_mint_endpoint(payload: AdminMintRequest) -> AdminTxResponse:
    try:
        result = admin_mint(payload.wallet_address, payload.amount)
    except RuleViolationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except BlockchainError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return AdminTxResponse(**result)


@router.post("/burn", response_model=AdminTxResponse)
def admin_burn_endpoint(payload: AdminBurnRequest) -> AdminTxResponse:
    try:
        result = admin_burn(payload.wallet_address, payload.amount)
    except RuleViolationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except BlockchainError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return AdminTxResponse(**result)


@router.get("/balance/{customer_id}", response_model=BalanceResponse)
def balance_endpoint(customer_id: UUID, db: Session = Depends(get_db_session)) -> BalanceResponse:
    try:
        result = get_customer_balance(db, customer_id, include_live=True)
    except RuleViolationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return BalanceResponse(**result)


@router.put("/customers/{customer_id}/wallet", status_code=status.HTTP_200_OK)
def update_wallet_endpoint(
    customer_id: UUID,
    payload: WalletUpdateRequest,
    db: Session = Depends(get_db_session),
) -> dict:
    try:
        customer = set_customer_wallet(db, customer_id, payload.wallet_address)
        db.commit()
    except RuleViolationError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidAddress as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {
        "customer_id": str(customer.customer_id),
        "wallet_address": customer.wallet_address,
    }
