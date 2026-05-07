from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_app_settings, get_db_session
from app.core.config import Settings
from app.repositories.account_repository import get_account_by_number, list_entries_for_date, update_account_status
from app.schemas.account import AccountCreate, AccountResponse, AccountStatusUpdate
from app.schemas.transaction_entry import TransactionEntryResponse
from app.services.account_service import open_account

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.post("", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
def create_account_endpoint(payload: AccountCreate, db: Session = Depends(get_db_session)) -> AccountResponse:
    account_number = open_account(db, customer_id=payload.customer_id, currency=payload.currency)
    db.commit()
    account = get_account_by_number(db, account_number)
    if account is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="No se pudo crear la cuenta")
    db.refresh(account)
    return account


@router.get("/{account_number}", response_model=AccountResponse)
def get_account(account_number: str, db: Session = Depends(get_db_session)) -> AccountResponse:
    account = get_account_by_number(db, account_number)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cuenta no encontrada")
    return account


@router.patch("/{account_number}/status", response_model=AccountResponse)
def patch_account_status(
    account_number: str,
    payload: AccountStatusUpdate,
    db: Session = Depends(get_db_session),
) -> AccountResponse:
    account = get_account_by_number(db, account_number)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cuenta no encontrada")

    update_account_status(db, account, payload.status)
    db.commit()
    db.refresh(account)
    return account


@router.get("/{account_number}/ledger", response_model=list[TransactionEntryResponse])
def get_account_ledger(
    account_number: str,
    day: date = Query(..., description="Fecha base en formato YYYY-MM-DD"),
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
) -> list[TransactionEntryResponse]:
    account = get_account_by_number(db, account_number)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cuenta no encontrada")

    tz = ZoneInfo(settings.timezone)
    day_start = datetime.combine(day, datetime.min.time(), tzinfo=tz)
    day_end = day_start + timedelta(days=1)

    entries = list_entries_for_date(db, account.account_id, day_start, day_end)
    return [TransactionEntryResponse.model_validate(entry) for entry in entries]
