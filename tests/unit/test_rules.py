"""Tests de reglas de negocio para validación de transacciones."""
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from app.core.enums import AccountStatus, CustomerStatus
from app.core.exceptions import RuleViolationError
from app.services.transaction_rules import (
    validate_account_active,
    validate_balance,
    validate_common_amount,
    validate_currency,
)


@pytest.mark.unit
class TestValidateCommonAmount:
    def test_valid_amount_passes(self):
        validate_common_amount(Decimal("100"))  # no excepción

    def test_amount_below_minimum_raises(self):
        with pytest.raises(RuleViolationError) as exc:
            validate_common_amount(Decimal("0"))
        assert exc.value.rule_code == "RULE_003"

    def test_amount_above_maximum_raises(self):
        with pytest.raises(RuleViolationError) as exc:
            validate_common_amount(Decimal("999999999999"))
        assert exc.value.rule_code == "RULE_002"


@pytest.mark.unit
class TestValidateBalance:
    def test_sufficient_balance_passes(self):
        account = MagicMock()
        account.balance = Decimal("1000")
        validate_balance(account, Decimal("500"))

    def test_exact_balance_passes(self):
        account = MagicMock()
        account.balance = Decimal("500")
        validate_balance(account, Decimal("500"))

    def test_insufficient_balance_raises(self):
        account = MagicMock()
        account.balance = Decimal("100")
        with pytest.raises(RuleViolationError) as exc:
            validate_balance(account, Decimal("500"))
        assert exc.value.rule_code == "RULE_001"


@pytest.mark.unit
class TestValidateCurrency:
    def test_matching_currency_passes(self):
        account = MagicMock()
        account.currency = "COP"
        validate_currency(account, "COP")

    def test_mismatched_currency_raises(self):
        account = MagicMock()
        account.currency = "COP"
        with pytest.raises(RuleViolationError) as exc:
            validate_currency(account, "USD")
        assert exc.value.rule_code == "RULE_007"


@pytest.mark.unit
class TestValidateAccountActive:
    def _build_account(self, *, customer_status=CustomerStatus.ACTIVE, account_status=AccountStatus.ACTIVE):
        account = MagicMock()
        account.customer.status = customer_status
        account.status = account_status
        return account

    def test_active_customer_and_account_passes(self):
        validate_account_active(self._build_account())

    def test_blocked_customer_raises(self):
        account = self._build_account(customer_status=CustomerStatus.BLOCKED)
        with pytest.raises(RuleViolationError) as exc:
            validate_account_active(account)
        assert exc.value.rule_code == "RULE_006"

    def test_debit_on_inactive_account_raises(self):
        account = self._build_account(account_status=AccountStatus.FROZEN)
        with pytest.raises(RuleViolationError):
            validate_account_active(account, allow_credit=False)

    def test_credit_on_closed_account_raises(self):
        account = self._build_account(account_status=AccountStatus.CLOSED)
        with pytest.raises(RuleViolationError):
            validate_account_active(account, allow_credit=True)
