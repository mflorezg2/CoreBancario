"""Tests de integración del bot WhatsApp.

Requieren:
- PostgreSQL corriendo con datos seed (User A, User B)
- Variables de entorno cargadas

Estos tests son READ-ONLY: no modifican datos. Para flujos que escriben (transferencia
exitosa) se mockea el adapter de blockchain y se hace rollback.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from app.db.session import SessionLocal
from app.models.customer import Customer
from app.whatsapp.bot import _sessions, handle_message
from sqlalchemy import select


USER_A_PHONE = "+573053507585"
USER_B_PHONE = "+573009999999"
UNKNOWN_PHONE = "+573000000000"


@pytest.fixture(autouse=True)
def reset_sessions():
    """Limpia sesiones del bot entre tests."""
    _sessions.clear()
    yield
    _sessions.clear()


@pytest.fixture(scope="module")
def db_has_seed_data() -> bool:
    """Verifica que existan los clientes de prueba antes de correr."""
    db = SessionLocal()
    try:
        a = db.execute(select(Customer).where(Customer.phone_number == USER_A_PHONE)).scalar_one_or_none()
        b = db.execute(select(Customer).where(Customer.phone_number == USER_B_PHONE)).scalar_one_or_none()
        return a is not None and b is not None
    finally:
        db.close()


@pytest.mark.integration
class TestBotReadCommands:
    """Comandos que solo leen — sin riesgo de afectar datos."""

    def test_unknown_phone_returns_not_registered(self):
        reply = handle_message(UNKNOWN_PHONE, "saldo")
        assert "no está registrado" in reply

    def test_saldo_returns_balance_in_cop(self, db_has_seed_data):
        if not db_has_seed_data:
            pytest.skip("Faltan clientes seed (User A/B) en la BD")
        reply = handle_message(USER_A_PHONE, "saldo")
        assert "Saldo de" in reply
        assert "COP" in reply
        assert "Wallet" in reply

    def test_historial_returns_movements_or_empty(self, db_has_seed_data):
        if not db_has_seed_data:
            pytest.skip("Faltan clientes seed")
        reply = handle_message(USER_A_PHONE, "historial")
        assert ("movimientos" in reply) or ("Sin movimientos" in reply)

    def test_help_command(self, db_has_seed_data):
        if not db_has_seed_data:
            pytest.skip("Faltan clientes seed")
        reply = handle_message(USER_A_PHONE, "Ver cuenta")
        assert "Comandos disponibles" in reply
        assert "saldo" in reply

    def test_unknown_command_suggests_help(self, db_has_seed_data):
        if not db_has_seed_data:
            pytest.skip("Faltan clientes seed")
        reply = handle_message(USER_A_PHONE, "asdkfjslkdfj")
        assert "No entendí" in reply
        assert "Ver cuenta" in reply


@pytest.mark.integration
class TestTransferValidations:
    """Valida los errores que NO ejecutan blockchain (no escriben nada)."""

    def test_self_transfer_rejected(self, db_has_seed_data):
        if not db_has_seed_data:
            pytest.skip("Faltan clientes seed")
        reply = handle_message(USER_A_PHONE, f"enviar 100 a {USER_A_PHONE}")
        assert "ti mismo" in reply

    def test_transfer_to_unknown_phone_rejected(self, db_has_seed_data):
        if not db_has_seed_data:
            pytest.skip("Faltan clientes seed")
        reply = handle_message(USER_A_PHONE, f"enviar 100 a {UNKNOWN_PHONE}")
        assert "no está registrado" in reply

    def test_transfer_excessive_amount_rejected(self, db_has_seed_data):
        if not db_has_seed_data:
            pytest.skip("Faltan clientes seed")
        reply = handle_message(USER_A_PHONE, f"enviar 999999999 a {USER_B_PHONE}")
        assert "insuficiente" in reply.lower()


@pytest.mark.integration
class TestPinFlow:
    """Flujo de PIN sin ejecutar la operación final (PIN incorrecto + cancelar)."""

    def test_pin_incorrect_decrements_attempts(self, db_has_seed_data):
        if not db_has_seed_data:
            pytest.skip("Faltan clientes seed")

        # Iniciar transferencia (estado en sesión)
        reply = handle_message(USER_A_PHONE, f"enviar 100 a {USER_B_PHONE}")
        assert "PIN" in reply

        # PIN incorrecto
        reply = handle_message(USER_A_PHONE, "0000")
        assert "incorrecto" in reply.lower()
        assert "Intentos restantes: 2" in reply

    def test_three_failed_pins_cancel_operation(self, db_has_seed_data):
        if not db_has_seed_data:
            pytest.skip("Faltan clientes seed")

        handle_message(USER_A_PHONE, f"enviar 100 a {USER_B_PHONE}")
        handle_message(USER_A_PHONE, "0000")
        handle_message(USER_A_PHONE, "0000")
        reply = handle_message(USER_A_PHONE, "0000")

        assert "Demasiados intentos" in reply or "cancelada" in reply

    def test_cancel_during_pending_transfer(self, db_has_seed_data):
        if not db_has_seed_data:
            pytest.skip("Faltan clientes seed")

        handle_message(USER_A_PHONE, f"enviar 100 a {USER_B_PHONE}")
        reply = handle_message(USER_A_PHONE, "cancelar")
        assert "cancelada" in reply.lower()
