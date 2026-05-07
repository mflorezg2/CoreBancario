"""Tests de funciones puras del bot (sin DB ni blockchain)."""
import pytest

from app.whatsapp.bot import _TRANSFER_PATTERN, _normalize_phone, _help_message


@pytest.mark.unit
class TestNormalizePhone:
    def test_adds_plus_prefix(self):
        assert _normalize_phone("573001234567") == "+573001234567"

    def test_keeps_existing_plus(self):
        assert _normalize_phone("+573001234567") == "+573001234567"

    def test_removes_spaces(self):
        assert _normalize_phone("+57 300 123 4567") == "+573001234567"

    def test_removes_dashes(self):
        assert _normalize_phone("+57-300-123-4567") == "+573001234567"


@pytest.mark.unit
class TestTransferPattern:
    def test_matches_simple_transfer(self):
        m = _TRANSFER_PATTERN.match("enviar 50 a +573001234567")
        assert m is not None
        assert m.group("amount") == "50"
        assert m.group("phone") == "+573001234567"

    def test_matches_decimal_amount(self):
        m = _TRANSFER_PATTERN.match("enviar 100.50 a +573001234567")
        assert m is not None
        assert m.group("amount") == "100.50"

    def test_matches_comma_decimal(self):
        m = _TRANSFER_PATTERN.match("enviar 100,50 a +573001234567")
        assert m is not None
        assert m.group("amount") == "100,50"

    def test_case_insensitive(self):
        m = _TRANSFER_PATTERN.match("ENVIAR 50 A +573001234567")
        assert m is not None

    def test_phone_with_spaces(self):
        m = _TRANSFER_PATTERN.match("enviar 50 a +57 300 1234567")
        assert m is not None

    def test_invalid_amount_does_not_match(self):
        assert _TRANSFER_PATTERN.match("enviar abc a +573001234567") is None

    def test_missing_phone_does_not_match(self):
        assert _TRANSFER_PATTERN.match("enviar 50") is None

    def test_short_phone_does_not_match(self):
        assert _TRANSFER_PATTERN.match("enviar 50 a 123") is None


@pytest.mark.unit
class TestHelpMessage:
    def test_lists_all_commands(self):
        msg = _help_message()
        assert "saldo" in msg
        assert "historial" in msg
        assert "enviar" in msg
        assert "Ver cuenta" in msg

    def test_mentions_pin(self):
        msg = _help_message()
        assert "PIN" in msg

    def test_uses_cop_currency(self):
        msg = _help_message()
        assert "COP" in msg
