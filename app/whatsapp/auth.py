"""Manejo de PIN para autenticación de operaciones vía WhatsApp."""
from __future__ import annotations

import hashlib
import hmac
import secrets


def hash_pin(pin: str) -> str:
    """Genera un hash con sal del PIN. Formato: salt$hash."""
    salt = secrets.token_hex(16)
    digest = hashlib.sha256(f"{salt}:{pin}".encode("utf-8")).hexdigest()
    return f"{salt}${digest}"


def verify_pin(pin: str, stored_hash: str | None) -> bool:
    if not stored_hash or "$" not in stored_hash:
        return False
    salt, expected = stored_hash.split("$", 1)
    digest = hashlib.sha256(f"{salt}:{pin}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(digest, expected)
