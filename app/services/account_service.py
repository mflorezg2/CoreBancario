import secrets
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.enums import CustomerStatus
from app.core.exceptions import RuleViolationError
from app.repositories.account_repository import create_account, get_account_by_number
from app.repositories.customer_repository import get_customer_by_id


def generate_account_number() -> str:
    """Genera un número pseudoaleatorio de 12 dígitos."""
    return "52" + "".join(str(secrets.randbelow(10)) for _ in range(10))


def open_account(db: Session, *, customer_id: UUID, currency: str) -> str:
    customer = get_customer_by_id(db, customer_id)
    if customer is None:
        raise RuleViolationError("ACCOUNT_001", "El cliente no existe")
    if customer.status != CustomerStatus.ACTIVE:
        raise RuleViolationError("ACCOUNT_002", "El cliente no está activo")

    account_number = generate_account_number()
    while get_account_by_number(db, account_number) is not None:
        account_number = generate_account_number()

    account = create_account(db, customer_id=customer_id, account_number=account_number, currency=currency)
    return account.account_number