from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.core.exceptions import RuleViolationError
from app.repositories.transaction_repository import get_by_reference
from app.schemas.transaction import (
    DepositRequest,
    TransactionResponse,
    TransferRequest,
    WithdrawRequest,
)
from app.services.transaction_service import process_deposit, process_transfer, process_withdrawal

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.post("/deposit", response_model=TransactionResponse, status_code=status.HTTP_202_ACCEPTED)
def deposit(payload: DepositRequest, db: Session = Depends(get_db_session)) -> TransactionResponse:
    try:
        process_deposit(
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

    txn = get_by_reference(db, payload.reference)
    if txn is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Transacción no encontrada")
    return TransactionResponse.model_validate(txn)


@router.post("/withdraw", response_model=TransactionResponse, status_code=status.HTTP_202_ACCEPTED)
def withdraw(payload: WithdrawRequest, db: Session = Depends(get_db_session)) -> TransactionResponse:
    try:
        process_withdrawal(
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

    txn = get_by_reference(db, payload.reference)
    if txn is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Transacción no encontrada")
    return TransactionResponse.model_validate(txn)


@router.post("/transfer", response_model=TransactionResponse, status_code=status.HTTP_202_ACCEPTED)
def transfer(payload: TransferRequest, db: Session = Depends(get_db_session)) -> TransactionResponse:
    try:
        process_transfer(
            db,
            source_account_number=payload.source_account_number,
            destination_account_number=payload.destination_account_number,
            amount=payload.amount,
            currency=payload.currency,
            reference=payload.reference,
        )
        db.commit()
    except RuleViolationError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    txn = get_by_reference(db, payload.reference)
    if txn is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Transacción no encontrada")
    return TransactionResponse.model_validate(txn)


@router.get("/{reference}", response_model=TransactionResponse)
def get_transaction(reference: str, db: Session = Depends(get_db_session)) -> TransactionResponse:
    txn = get_by_reference(db, reference)
    if txn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transacción no encontrada")
    return TransactionResponse.model_validate(txn)
