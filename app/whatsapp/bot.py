"""Lógica conversacional del bot de WhatsApp.

Comandos soportados:
- saldo                      → muestra balance fiat + onchain
- historial                  → últimas 5 transacciones
- enviar <monto> a <tel>     → inicia transferencia P2P (pide PIN)
- ayuda                      → menú

Estado conversacional:
- Para confirmar transferencias se usa una sesión en memoria por número.
  Tras "enviar X a Y" el usuario debe responder con su PIN para confirmar.
"""
from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.blockchain.exceptions import BlockchainError
from app.core.exceptions import RuleViolationError
from app.db.session import transaction_scope
from app.models.account import Account
from app.models.blockchain_event import BlockchainEvent
from app.models.customer import Customer
from app.services.onchain_service import process_p2p_transfer
from app.whatsapp.auth import verify_pin

logger = logging.getLogger("bankchain.whatsapp.bot")

_TRANSFER_PATTERN = re.compile(
    r"^enviar\s+(?P<amount>[\d.,]+)\s+a\s+(?P<phone>\+?\d[\d\s-]{6,})$",
    re.IGNORECASE,
)


@dataclass
class PendingTransfer:
    from_customer_id: uuid.UUID
    to_customer_id: uuid.UUID
    to_phone: str
    amount: Decimal


@dataclass
class Session_:
    pending_transfer: PendingTransfer | None = None
    pin_attempts: int = 0


_sessions: dict[str, Session_] = {}


def _get_session(phone: str) -> Session_:
    sess = _sessions.get(phone)
    if sess is None:
        sess = Session_()
        _sessions[phone] = sess
    return sess


def _clear_session(phone: str) -> None:
    _sessions.pop(phone, None)


def _normalize_phone(phone: str) -> str:
    cleaned = re.sub(r"[\s-]", "", phone)
    if not cleaned.startswith("+"):
        cleaned = "+" + cleaned
    return cleaned


def _find_customer_by_phone(db: Session, phone: str) -> Customer | None:
    return db.execute(
        select(Customer).where(Customer.phone_number == phone)
    ).scalar_one_or_none()


def _format_balance(db: Session, customer: Customer) -> str:
    accounts = db.execute(
        select(Account).where(Account.customer_id == customer.customer_id)
    ).scalars().all()

    if not accounts:
        return "No tienes cuentas registradas."

    fiat_total = sum((a.balance for a in accounts), start=Decimal("0"))
    onchain_total = sum((a.onchain_balance for a in accounts), start=Decimal("0"))

    lines = [
        f"💰 *Saldo de {customer.full_name}*",
        f"• Cuenta: ${fiat_total:,.2f} COP",
        f"• On-chain: ${onchain_total:,.2f} COP",
    ]
    if customer.wallet_address:
        lines.append(f"• Wallet: {customer.wallet_address[:10]}...{customer.wallet_address[-6:]}")
    return "\n".join(lines)


def _format_history(db: Session, customer: Customer) -> str:
    if not customer.wallet_address:
        return "No tienes wallet vinculada."

    wallet = customer.wallet_address.lower()
    events = db.execute(
        select(BlockchainEvent)
        .where(
            (BlockchainEvent.from_address.ilike(wallet))
            | (BlockchainEvent.to_address.ilike(wallet))
        )
        .order_by(BlockchainEvent.block_number.desc())
        .limit(5)
    ).scalars().all()

    if not events:
        return "📜 Sin movimientos registrados."

    lines = ["📜 *Últimos 5 movimientos:*"]
    for ev in events:
        sign = "+" if (ev.to_address and ev.to_address.lower() == wallet) else "-"
        type_label = ev.event_type.value if hasattr(ev.event_type, "value") else str(ev.event_type)
        lines.append(f"• {sign}${ev.amount:,.2f} COP ({type_label})")
    return "\n".join(lines)


def _help_message() -> str:
    return (
        "🏦 *BankChain Bot*\n\n"
        "Comandos disponibles:\n"
        "• *saldo* — ver balance\n"
        "• *historial* — últimas transacciones\n"
        "• *enviar <monto> a <teléfono>*\n"
        "  ej: enviar 50000 a +573001234567 (en COP)\n"
        "• *Ver cuenta* — este menú\n\n"
        "Para confirmar una transferencia, responde con tu PIN."
    )


def handle_message(phone: str, message: str) -> str:
    """Procesa un mensaje entrante y retorna la respuesta a enviar."""
    phone = _normalize_phone(phone)
    text = (message or "").strip()
    text_lower = text.lower()

    with transaction_scope() as db:
        customer = _find_customer_by_phone(db, phone)
        if customer is None:
            return (
                "❌ Tu número no está registrado en BankChain.\n"
                "Contacta al banco para vincularlo."
            )

        session = _get_session(phone)

        # Si hay una transferencia pendiente, este mensaje debería ser el PIN
        if session.pending_transfer is not None:
            return _handle_pin_confirmation(db, customer, session, text)

        if text_lower in {"saldo", "balance"}:
            return _format_balance(db, customer)

        if text_lower in {"historial", "history"}:
            return _format_history(db, customer)

        if text_lower in {"ver cuenta", "ver mi cuenta", "menu", "menú", "hola", "hi", "hello"}:
            return _help_message()

        match = _TRANSFER_PATTERN.match(text)
        if match:
            return _start_transfer(db, customer, session, match)

        if text_lower in {"cancelar", "cancel"}:
            _clear_session(phone)
            return "✓ Operación cancelada."

        return "❓ No entendí. Escribe *Ver cuenta* para ver los comandos."


def _start_transfer(
    db: Session, sender: Customer, session: Session_, match: re.Match
) -> str:
    amount_str = match.group("amount").replace(",", ".")
    try:
        amount = Decimal(amount_str)
    except InvalidOperation:
        return "❌ Monto inválido."

    if amount <= 0:
        return "❌ El monto debe ser mayor a cero."

    to_phone = _normalize_phone(match.group("phone"))
    receiver = _find_customer_by_phone(db, to_phone)
    if receiver is None:
        return f"❌ El número {to_phone} no está registrado en BankChain."

    if receiver.customer_id == sender.customer_id:
        return "❌ No puedes enviarte tokens a ti mismo."

    if not sender.wallet_address or not receiver.wallet_address:
        return "❌ Faltan wallets vinculadas (remitente o destinatario)."

    sender_account = db.execute(
        select(Account).where(Account.customer_id == sender.customer_id)
    ).scalar_one_or_none()
    if sender_account is None or sender_account.onchain_balance < amount:
        return "❌ Saldo on-chain insuficiente."

    if sender.whatsapp_pin_hash is None:
        return "❌ No tienes PIN configurado. Contacta al banco."

    session.pending_transfer = PendingTransfer(
        from_customer_id=sender.customer_id,
        to_customer_id=receiver.customer_id,
        to_phone=to_phone,
        amount=amount,
    )
    session.pin_attempts = 0

    return (
        f"🔐 Vas a enviar *${amount:,.2f} COP* a *{receiver.full_name}*.\n"
        f"Saldo actual: ${sender_account.onchain_balance:,.2f} COP\n"
        f"Saldo final: ${sender_account.onchain_balance - amount:,.2f} COP\n\n"
        f"Responde con tu *PIN* para confirmar o escribe *cancelar*."
    )


def _handle_pin_confirmation(
    db: Session, sender: Customer, session: Session_, text: str
) -> str:
    pending = session.pending_transfer
    assert pending is not None

    if text.lower() in {"cancelar", "cancel"}:
        session.pending_transfer = None
        return "✓ Transferencia cancelada."

    if not verify_pin(text, sender.whatsapp_pin_hash):
        session.pin_attempts += 1
        if session.pin_attempts >= 3:
            session.pending_transfer = None
            session.pin_attempts = 0
            return "🔒 Demasiados intentos. Operación cancelada."
        return f"❌ PIN incorrecto. Intentos restantes: {3 - session.pin_attempts}"

    reference = f"wsp-{uuid.uuid4().hex[:12]}"
    try:
        result = process_p2p_transfer(
            db,
            from_customer_id=pending.from_customer_id,
            to_customer_id=pending.to_customer_id,
            amount=pending.amount,
            reference=reference,
        )
    except RuleViolationError as exc:
        session.pending_transfer = None
        session.pin_attempts = 0
        return f"❌ {exc}"
    except BlockchainError as exc:
        session.pending_transfer = None
        session.pin_attempts = 0
        logger.exception("p2p transfer falló: %s", exc)
        return "❌ Error al ejecutar en blockchain. Intenta nuevamente."
    except Exception as exc:
        session.pending_transfer = None
        session.pin_attempts = 0
        logger.exception("p2p transfer error inesperado: %s", exc)
        return "❌ Error inesperado. La operación pudo haberse ejecutado parcialmente."

    session.pending_transfer = None
    session.pin_attempts = 0
    return (
        f"✅ Transferencia exitosa\n"
        f"• Monto: ${result['amount']:,.2f} COP\n"
        f"• Burn tx: {result['burn_tx_hash'][:14]}...\n"
        f"• Mint tx: {result['mint_tx_hash'][:14]}...\n"
        f"• Tu saldo aprox: ${result['sender_onchain_balance']:,.2f} COP"
    )
