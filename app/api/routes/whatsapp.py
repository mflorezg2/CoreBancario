from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.models.customer import Customer
from app.schemas.whatsapp import WhatsAppLinkRequest, WhatsAppLinkResponse
from app.whatsapp.auth import hash_pin

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])


def _normalize_phone(phone: str) -> str:
    cleaned = phone.replace(" ", "").replace("-", "")
    if not cleaned.startswith("+"):
        cleaned = "+" + cleaned
    return cleaned


def _ensure_pin_digits(pin: str) -> None:
    if not pin.isdigit():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El PIN debe contener solo dígitos",
        )


@router.put("/customers/{customer_id}/link", response_model=WhatsAppLinkResponse)
def link_whatsapp(
    customer_id: UUID,
    payload: WhatsAppLinkRequest,
    db: Session = Depends(get_db_session),
) -> WhatsAppLinkResponse:
    """Vincula un número de WhatsApp y configura un PIN para el cliente."""
    _ensure_pin_digits(payload.pin)

    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cliente no encontrado"
        )

    phone = _normalize_phone(payload.phone_number)

    other = (
        db.query(Customer)
        .filter(Customer.phone_number == phone, Customer.customer_id != customer.customer_id)
        .first()
    )
    if other is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ese número ya está vinculado a otro cliente",
        )

    customer.phone_number = phone
    customer.whatsapp_pin_hash = hash_pin(payload.pin)
    db.commit()

    return WhatsAppLinkResponse(
        customer_id=str(customer.customer_id),
        phone_number=customer.phone_number,
        has_pin=customer.whatsapp_pin_hash is not None,
    )


@router.delete("/customers/{customer_id}/link", status_code=status.HTTP_204_NO_CONTENT)
def unlink_whatsapp(customer_id: UUID, db: Session = Depends(get_db_session)) -> None:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cliente no encontrado"
        )
    customer.phone_number = None
    customer.whatsapp_pin_hash = None
    db.commit()
