import logging
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.blockchain.adapter import BlockchainAdapter, get_adapter
from app.blockchain.exceptions import BlockchainError, InvalidAddress
from app.core.enums import EntryDirection, TransactionStatus, TransactionType
from app.core.exceptions import RuleViolationError
from app.models.account import Account
from app.models.customer import Customer
from app.repositories.account_repository import get_account_by_number, update_balance
from app.repositories.transaction_repository import (
    create_entry,
    create_transaction,
    get_by_reference,
    mark_posted,
)
from app.services.transaction_rules import (
    validate_account_active,
    validate_balance,
    validate_common_amount,
    validate_currency,
)

logger = logging.getLogger(__name__)


def _lock_account(db: Session, account: Account) -> Account:
    stmt = (
        select(Account)
        .options(selectinload(Account.customer))
        .where(Account.account_id == account.account_id)
        .with_for_update()
    )
    return db.execute(stmt).scalar_one()


def _resolve_wallet(account: Account) -> str:
    customer: Customer | None = account.customer
    if customer is None or not customer.wallet_address:
        raise RuleViolationError(
            "BC_001", "El cliente no tiene wallet_address registrada"
        )
    return customer.wallet_address


def process_onchain_deposit(
    db: Session,
    *,
    account_number: str,
    amount: Decimal,
    currency: str,
    reference: str,
    adapter: BlockchainAdapter | None = None,
) -> dict[str, Any]:
    """Acredita fiat en el Core y mintea PESOT al wallet del cliente en la misma operación.

    Estrategia: ejecuta primero la transacción on-chain. Si falla, la BD no se
    modifica. Si tiene éxito, persiste la Transaction con tx_hash y actualiza saldos.
    """
    adapter = adapter or get_adapter()

    existing = get_by_reference(db, reference)
    if existing is not None:
        return _existing_response(existing)

    account = get_account_by_number(db, account_number)
    if account is None:
        raise RuleViolationError("BC_002", "Cuenta destino no encontrada")

    validate_common_amount(amount)
    validate_currency(account, currency)
    validate_account_active(account, allow_credit=True)
    wallet = _resolve_wallet(account)

    try:
        receipt = adapter.mint(wallet, amount)
    except BlockchainError as exc:
        logger.error("mint falló para %s (ref=%s): %s", wallet, reference, exc)
        raise

    tx_hash = receipt["tx_hash"]
    block_number = receipt["block_number"]

    txn = create_transaction(
        db,
        type=TransactionType.DEPOSIT,
        amount=amount,
        currency=currency,
        reference=reference,
        source_account_id=None,
        destination_account_id=account.account_id,
    )
    txn.tx_hash = tx_hash

    account_locked = _lock_account(db, account)
    balance_before = account_locked.balance
    new_balance = balance_before + amount
    update_balance(db, account_locked, new_balance)
    account_locked.onchain_balance = account_locked.onchain_balance + amount

    create_entry(
        db,
        transaction_id=txn.transaction_id,
        account_id=account_locked.account_id,
        direction=EntryDirection.CREDIT,
        amount=amount,
        balance_before=balance_before,
        balance_after=new_balance,
    )
    mark_posted(db, txn)

    return {
        "transaction_id": txn.transaction_id,
        "reference": reference,
        "amount": amount,
        "tx_hash": tx_hash,
        "block_number": block_number,
        "status": TransactionStatus.POSTED.value,
        "onchain_balance": account_locked.onchain_balance,
    }


def process_onchain_withdrawal(
    db: Session,
    *,
    account_number: str,
    amount: Decimal,
    currency: str,
    reference: str,
    adapter: BlockchainAdapter | None = None,
) -> dict[str, Any]:
    """Debita fiat del Core y quema PESOT del wallet del cliente."""
    adapter = adapter or get_adapter()

    existing = get_by_reference(db, reference)
    if existing is not None:
        return _existing_response(existing)

    account = get_account_by_number(db, account_number)
    if account is None:
        raise RuleViolationError("BC_003", "Cuenta origen no encontrada")

    validate_common_amount(amount)
    validate_currency(account, currency)
    validate_account_active(account, allow_credit=False)
    wallet = _resolve_wallet(account)

    account_locked = _lock_account(db, account)
    validate_balance(account_locked, amount)

    if account_locked.onchain_balance < amount:
        raise RuleViolationError(
            "BC_004", "Saldo on-chain insuficiente para quemar tokens"
        )

    try:
        receipt = adapter.burn(wallet, amount)
    except BlockchainError as exc:
        logger.error("burn falló para %s (ref=%s): %s", wallet, reference, exc)
        raise

    tx_hash = receipt["tx_hash"]
    block_number = receipt["block_number"]

    txn = create_transaction(
        db,
        type=TransactionType.WITHDRAWAL,
        amount=amount,
        currency=currency,
        reference=reference,
        source_account_id=account_locked.account_id,
        destination_account_id=None,
    )
    txn.tx_hash = tx_hash

    balance_before = account_locked.balance
    new_balance = balance_before - amount
    update_balance(db, account_locked, new_balance)
    account_locked.onchain_balance = account_locked.onchain_balance - amount

    create_entry(
        db,
        transaction_id=txn.transaction_id,
        account_id=account_locked.account_id,
        direction=EntryDirection.DEBIT,
        amount=amount,
        balance_before=balance_before,
        balance_after=new_balance,
    )
    mark_posted(db, txn)

    return {
        "transaction_id": txn.transaction_id,
        "reference": reference,
        "amount": amount,
        "tx_hash": tx_hash,
        "block_number": block_number,
        "status": TransactionStatus.POSTED.value,
        "onchain_balance": account_locked.onchain_balance,
    }


def admin_mint(wallet_address: str, amount: Decimal, adapter: BlockchainAdapter | None = None) -> dict[str, Any]:
    adapter = adapter or get_adapter()
    try:
        receipt = adapter.mint(wallet_address, amount)
    except InvalidAddress as exc:
        raise RuleViolationError("BC_010", str(exc)) from exc
    return {
        "tx_hash": receipt["tx_hash"],
        "block_number": receipt["block_number"],
        "wallet_address": adapter.normalize_address(wallet_address),
        "amount": amount,
        "operation": "mint",
    }


def admin_burn(wallet_address: str, amount: Decimal, adapter: BlockchainAdapter | None = None) -> dict[str, Any]:
    adapter = adapter or get_adapter()
    try:
        receipt = adapter.burn(wallet_address, amount)
    except InvalidAddress as exc:
        raise RuleViolationError("BC_011", str(exc)) from exc
    return {
        "tx_hash": receipt["tx_hash"],
        "block_number": receipt["block_number"],
        "wallet_address": adapter.normalize_address(wallet_address),
        "amount": amount,
        "operation": "burn",
    }


def process_p2p_transfer(
    db: Session,
    *,
    from_customer_id,
    to_customer_id,
    amount: Decimal,
    reference: str,
    adapter: BlockchainAdapter | None = None,
) -> dict[str, Any]:
    """Transferencia P2P entre dos clientes orquestada por el banco.

    Implementación: burn(wallet_origen) + mint(wallet_destino). Efecto neto
    equivalente a un transfer ERC-20, pero ejecutado y firmado por la tesorería
    para que el cliente origen no requiera ETH para gas. Las cuentas internas
    (fiat) no se afectan, solo los balances on-chain.
    """
    adapter = adapter or get_adapter()

    existing = get_by_reference(db, reference)
    if existing is not None:
        return _existing_response(existing)

    sender = db.get(Customer, from_customer_id)
    if sender is None or not sender.wallet_address:
        raise RuleViolationError("BC_030", "Remitente sin wallet registrada")

    receiver = db.get(Customer, to_customer_id)
    if receiver is None or not receiver.wallet_address:
        raise RuleViolationError("BC_031", "Destinatario sin wallet registrada")

    if sender.customer_id == receiver.customer_id:
        raise RuleViolationError("BC_032", "No puedes transferir a ti mismo")

    validate_common_amount(amount)

    sender_account = db.execute(
        select(Account).where(Account.customer_id == sender.customer_id)
    ).scalar_one_or_none()
    if sender_account is None:
        raise RuleViolationError("BC_033", "Remitente sin cuenta")

    receiver_account = db.execute(
        select(Account).where(Account.customer_id == receiver.customer_id)
    ).scalar_one_or_none()
    if receiver_account is None:
        raise RuleViolationError("BC_034", "Destinatario sin cuenta")

    if sender_account.onchain_balance < amount:
        raise RuleViolationError("BC_035", "Saldo on-chain insuficiente")

    sender_balance_before = sender_account.onchain_balance
    receiver_balance_before = receiver_account.onchain_balance

    try:
        burn_receipt = adapter.burn(sender.wallet_address, amount)
    except BlockchainError as exc:
        logger.error("p2p burn falló (ref=%s): %s", reference, exc)
        raise

    try:
        mint_receipt = adapter.mint(receiver.wallet_address, amount)
    except BlockchainError as exc:
        logger.error(
            "p2p mint falló tras burn exitoso (ref=%s burn_tx=%s): %s",
            reference,
            burn_receipt["tx_hash"],
            exc,
        )
        raise

    # Nota: NO actualizamos onchain_balance manualmente. El listener detectará
    # los eventos BURN/MINT y reconciliará los balances en la BD.
    return {
        "reference": reference,
        "amount": amount,
        "from_wallet": sender.wallet_address,
        "to_wallet": receiver.wallet_address,
        "burn_tx_hash": burn_receipt["tx_hash"],
        "mint_tx_hash": mint_receipt["tx_hash"],
        "sender_onchain_balance": sender_balance_before - amount,
        "receiver_onchain_balance": receiver_balance_before + amount,
    }


def get_customer_balance(
    db: Session,
    customer_id,
    *,
    include_live: bool = True,
    adapter: BlockchainAdapter | None = None,
) -> dict[str, Any]:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise RuleViolationError("BC_020", "Cliente no encontrado")

    stmt = select(Account).where(Account.customer_id == customer.customer_id)
    accounts = db.execute(stmt).scalars().all()

    fiat_total = sum((a.balance for a in accounts), start=Decimal("0"))
    onchain_total_db = sum((a.onchain_balance for a in accounts), start=Decimal("0"))

    onchain_live: Decimal | None = None
    if include_live and customer.wallet_address:
        adapter = adapter or get_adapter()
        try:
            onchain_live = adapter.get_balance(customer.wallet_address)
        except BlockchainError as exc:
            logger.warning("No se pudo leer balance live para %s: %s", customer.wallet_address, exc)

    return {
        "customer_id": customer.customer_id,
        "wallet_address": customer.wallet_address,
        "fiat_balance": fiat_total,
        "onchain_balance_db": onchain_total_db,
        "onchain_balance_live": onchain_live,
        "accounts": [
            {
                "account_id": str(a.account_id),
                "account_number": a.account_number,
                "fiat_balance": a.balance,
                "onchain_balance": a.onchain_balance,
            }
            for a in accounts
        ],
    }


def set_customer_wallet(
    db: Session,
    customer_id,
    wallet_address: str,
    adapter: BlockchainAdapter | None = None,
) -> Customer:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise RuleViolationError("BC_021", "Cliente no encontrado")
    adapter = adapter or get_adapter()
    customer.wallet_address = adapter.normalize_address(wallet_address)
    db.flush()
    return customer


def _existing_response(txn) -> dict[str, Any]:
    return {
        "transaction_id": txn.transaction_id,
        "reference": txn.reference,
        "amount": txn.amount,
        "tx_hash": txn.tx_hash or "",
        "block_number": 0,
        "status": txn.status.value if hasattr(txn.status, "value") else str(txn.status),
        "onchain_balance": Decimal("0"),
    }
