from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.core.enums import AccountStatus, CustomerStatus, TransactionStatus, TransactionType
from app.core.exceptions import RuleViolationError
from app.models.account import Account
from app.models.transaction import Transaction

settings = get_settings()


def _get_day_window(now: datetime) -> tuple[datetime, datetime]:
    tz = ZoneInfo(settings.timezone)
    localized = now.astimezone(tz)
    start = localized.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    return start.astimezone(ZoneInfo("UTC")), end.astimezone(ZoneInfo("UTC"))


def ensure_idempotency(db: Session, reference: str) -> Transaction | None:
    stmt = select(Transaction).where(Transaction.reference == reference)
    existing = db.execute(stmt).scalar_one_or_none()
    return existing


def validate_common_amount(amount: Decimal) -> None:
    if amount < settings.min_per_transaction:
        raise RuleViolationError("RULE_003", "Monto inferior al mínimo permitido")
    if amount > settings.max_per_transaction:
        raise RuleViolationError("RULE_002", "Monto excede el máximo permitido")


def validate_account_active(account: Account, *, allow_credit: bool = True) -> None:
    customer_status = account.customer.status if account.customer else CustomerStatus.BLOCKED
    if customer_status != CustomerStatus.ACTIVE:
        raise RuleViolationError("RULE_006", "El cliente no se encuentra activo")
    if not allow_credit and account.status != AccountStatus.ACTIVE:
        raise RuleViolationError("RULE_006", "La cuenta debe estar activa para débitos")
    if allow_credit and account.status == AccountStatus.CLOSED:
        raise RuleViolationError("RULE_006", "No se permiten créditos en cuentas cerradas")


def validate_currency(account: Account, currency: str) -> None:
    if account.currency != currency:
        raise RuleViolationError("RULE_007", "La moneda no coincide con la cuenta")


def validate_balance(account: Account, amount: Decimal) -> None:
    if account.balance < amount:
        raise RuleViolationError("RULE_001", "Saldo insuficiente para procesar la operación")


def validate_daily_limits(db: Session, account: Account, *, amount: Decimal, txn_type: TransactionType, now: datetime) -> None:
    start, end = _get_day_window(now)
    if txn_type in {TransactionType.WITHDRAWAL, TransactionType.TRANSFER}:
        stmt_amount = (
            select(Transaction.amount).where(
                Transaction.source_account_id == account.account_id,
                Transaction.status == TransactionStatus.POSTED,
                Transaction.type.in_([TransactionType.WITHDRAWAL, TransactionType.TRANSFER]),
                Transaction.requested_at >= start,
                Transaction.requested_at < end,
            )
        )
        amounts = db.execute(stmt_amount).scalars().all()
        total = sum((amount or Decimal("0")) for amount in amounts)
        if total + amount > settings.daily_amount_limit:
            raise RuleViolationError("RULE_004", "Se supera el límite diario de monto")

    if txn_type == TransactionType.TRANSFER:
        stmt_count = (
            select(Transaction.transaction_id)
            .where(
                Transaction.source_account_id == account.account_id,
                Transaction.status == TransactionStatus.POSTED,
                Transaction.type == TransactionType.TRANSFER,
                Transaction.requested_at >= start,
                Transaction.requested_at < end,
            )
        )
        count = len(db.execute(stmt_count).all())
        if count + 1 > settings.daily_txn_limit:
            raise RuleViolationError("RULE_005", "Se supera el número diario de transferencias")