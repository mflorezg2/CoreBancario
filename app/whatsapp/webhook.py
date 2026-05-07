"""Webhook receptor para mensajes entrantes de Twilio WhatsApp."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Form, Response

from app.whatsapp.bot import handle_message
from app.whatsapp.client import get_whatsapp_client

logger = logging.getLogger("bankchain.whatsapp.webhook")

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/whatsapp")
def whatsapp_webhook(
    From: str = Form(...),
    Body: str = Form(""),
) -> Response:
    """Recibe mensaje entrante de Twilio y responde vía API.

    Twilio envía los datos como application/x-www-form-urlencoded con campos
    `From` (formato `whatsapp:+57300...`) y `Body` (texto del mensaje).
    """
    phone = From.replace("whatsapp:", "")
    logger.info("whatsapp.in from=%s body=%r", phone, Body)

    try:
        reply = handle_message(phone, Body)
    except Exception:
        logger.exception("whatsapp.handle falló")
        reply = "⚠️ Error procesando el mensaje. Intenta más tarde."

    try:
        get_whatsapp_client().send(phone, reply)
    except Exception:
        logger.exception("whatsapp.reply falló")

    return Response(content="<Response/>", media_type="application/xml")
