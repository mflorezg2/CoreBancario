"""Tests de integración del flujo de transferencias P2P (con blockchain mockeada)."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from app.core.exceptions import RuleViolationError
from app.services.onchain_service import process_p2p_transfer


@pytest.mark.integration
class TestP2PTransferLogic:
    """Verifica las validaciones del servicio P2P sin tocar blockchain."""

    def _build_customer(self, customer_id: str, wallet: str | None = None):
        c = MagicMock()
        c.customer_id = customer_id
        c.wallet_address = wallet
        return c

    def test_sender_without_wallet_rejected(self):
        db = MagicMock()
        db.execute.return_value.scalar_one_or_none.return_value = None
        db.get.side_effect = lambda model, cid: self._build_customer(cid, wallet=None)

        with pytest.raises(RuleViolationError) as exc:
            process_p2p_transfer(
                db,
                from_customer_id="A",
                to_customer_id="B",
                amount=Decimal("100"),
                reference="test-ref-1",
                adapter=MagicMock(),
            )
        assert exc.value.rule_code == "BC_030"

    def test_self_transfer_rejected(self):
        db = MagicMock()
        db.execute.return_value.scalar_one_or_none.return_value = None
        db.get.side_effect = lambda model, cid: self._build_customer(
            cid, wallet="0x6BE0A08beb0D619e53804Bc77e9f5D814326c10a"
        )

        with pytest.raises(RuleViolationError) as exc:
            process_p2p_transfer(
                db,
                from_customer_id="SAME",
                to_customer_id="SAME",
                amount=Decimal("100"),
                reference="test-ref-2",
                adapter=MagicMock(),
            )
        assert exc.value.rule_code == "BC_032"
