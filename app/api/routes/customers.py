from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.blockchain.adapter import get_adapter
from app.blockchain.exceptions import InvalidAddress
from app.repositories.customer_repository import create_customer, get_customer_by_document
from app.schemas.customer import CustomerCreate, CustomerResponse

router = APIRouter(prefix="/customers", tags=["customers"])


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer_endpoint(payload: CustomerCreate, db: Session = Depends(get_db_session)) -> CustomerResponse:
    if get_customer_by_document(db, payload.document_number):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Documento ya registrado")

    wallet_address = payload.wallet_address
    if wallet_address is not None:
        try:
            wallet_address = get_adapter().normalize_address(wallet_address)
        except InvalidAddress as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    customer = create_customer(
        db,
        full_name=payload.full_name,
        document_number=payload.document_number,
        wallet_address=wallet_address,
    )
    db.commit()
    db.refresh(customer)
    return customer