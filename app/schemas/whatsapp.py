from pydantic import BaseModel, Field


class WhatsAppLinkRequest(BaseModel):
    phone_number: str = Field(..., min_length=8, max_length=20, description="Ej: +573001234567")
    pin: str = Field(..., min_length=4, max_length=8, description="PIN de 4-8 dígitos")


class WhatsAppLinkResponse(BaseModel):
    customer_id: str
    phone_number: str
    has_pin: bool
