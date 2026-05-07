"""Tests del manejo de PIN para autenticación de operaciones vía WhatsApp."""
import pytest

from app.whatsapp.auth import hash_pin, verify_pin


@pytest.mark.unit
class TestHashPin:
    def test_hash_format_includes_salt_and_digest(self):
        result = hash_pin("1234")
        assert "$" in result
        salt, digest = result.split("$", 1)
        assert len(salt) == 32  # token_hex(16) → 32 caracteres
        assert len(digest) == 64  # sha256 → 64 hex

    def test_same_pin_generates_different_hashes(self):
        h1 = hash_pin("1234")
        h2 = hash_pin("1234")
        assert h1 != h2  # salt aleatorio garantiza unicidad


@pytest.mark.unit
class TestVerifyPin:
    def test_verify_correct_pin(self):
        stored = hash_pin("1234")
        assert verify_pin("1234", stored) is True

    def test_verify_incorrect_pin(self):
        stored = hash_pin("1234")
        assert verify_pin("0000", stored) is False

    def test_verify_pin_against_none_hash(self):
        assert verify_pin("1234", None) is False

    def test_verify_pin_against_empty_hash(self):
        assert verify_pin("1234", "") is False

    def test_verify_pin_against_malformed_hash(self):
        assert verify_pin("1234", "no_dollar_sign") is False

    def test_verify_is_case_sensitive_for_alphanumeric_pin(self):
        stored = hash_pin("AbC123")
        assert verify_pin("AbC123", stored) is True
        assert verify_pin("abc123", stored) is False
