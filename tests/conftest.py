"""Fixtures compartidos para todos los tests."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock

import pytest


@pytest.fixture
def mock_blockchain_adapter() -> MagicMock:
    """Adapter mock que simula respuestas exitosas de blockchain."""
    adapter = MagicMock()
    adapter.mint.return_value = {
        "tx_hash": "0xmint1234567890abcdef",
        "block_number": 999999,
    }
    adapter.burn.return_value = {
        "tx_hash": "0xburn1234567890abcdef",
        "block_number": 999998,
    }
    adapter.get_balance.return_value = Decimal("10000")
    adapter.normalize_address.side_effect = lambda a: a
    return adapter


@pytest.fixture
def patch_get_adapter(monkeypatch, mock_blockchain_adapter):
    """Reemplaza get_adapter() globalmente por uno mockeado."""
    from app.blockchain import adapter as adapter_module
    from app.services import onchain_service

    monkeypatch.setattr(adapter_module, "get_adapter", lambda: mock_blockchain_adapter)
    monkeypatch.setattr(onchain_service, "get_adapter", lambda: mock_blockchain_adapter)
    return mock_blockchain_adapter
