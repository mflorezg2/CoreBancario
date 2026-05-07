"""Cliente Twilio para enviar mensajes de WhatsApp."""
from __future__ import annotations

import logging
from functools import lru_cache

from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

from app.whatsapp.config import WhatsAppSettings, get_whatsapp_settings

logger = logging.getLogger("bankchain.whatsapp.client")


class WhatsAppClient:
    def __init__(self, settings: WhatsAppSettings | None = None) -> None:
        self._settings = settings or get_whatsapp_settings()
        self._client = Client(self._settings.twilio_account_sid, self._settings.twilio_auth_token)
        self._from = f"whatsapp:{self._settings.twilio_sandbox_number}"

    def send(self, to_phone: str, body: str) -> str:
        """Envía un mensaje de WhatsApp y retorna el SID del mensaje."""
        to = to_phone if to_phone.startswith("whatsapp:") else f"whatsapp:{to_phone}"
        try:
            message = self._client.messages.create(from_=self._from, to=to, body=body)
        except TwilioRestException as exc:
            logger.error("twilio.send falló to=%s err=%s", to, exc)
            raise
        logger.info("twilio.send ok to=%s sid=%s", to, message.sid)
        return message.sid


@lru_cache
def get_whatsapp_client() -> WhatsAppClient:
    return WhatsAppClient()
