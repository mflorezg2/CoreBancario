"""Listener de eventos de PesoToken.

Ejecutar como proceso separado:

    python -m app.blockchain.listener

Escucha eventos `Transfer` del contrato en Sepolia (que incluyen mint y burn
como casos especiales con `from`/`to` = 0x0), los persiste en `blockchain_events`
y reconcilia los saldos de las cuentas (`onchain_balance` y el saldo fiat
`balance`, mantenidos en equivalencia 1:1) cuando alguna de las direcciones
pertenece a un cliente registrado en el Core.
"""
from __future__ import annotations

import logging
import signal
import time
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session
from web3.exceptions import Web3Exception

from app.blockchain.adapter import BlockchainAdapter, from_token_units, get_adapter
from app.blockchain.config import get_blockchain_settings
from app.core.enums import BlockchainEventType
from app.db.session import transaction_scope
from app.models.account import Account
from app.repositories.blockchain_repository import (
    get_customer_by_wallet,
    get_listener_state,
    record_event,
    upsert_listener_state,
)

logger = logging.getLogger("bankchain.listener")

LISTENER_NAME = "peso_token"
ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"

_shutdown = False


def _install_signal_handlers() -> None:
    def _handler(signum: int, _frame: Any) -> None:
        global _shutdown
        logger.info("Señal %s recibida, terminando listener…", signum)
        _shutdown = True

    signal.signal(signal.SIGINT, _handler)
    signal.signal(signal.SIGTERM, _handler)


def _initial_from_block(db: Session, default_start: int, latest: int) -> int:
    """Determina el primer bloque a procesar (inclusive).

    - Si hay cursor guardado, reanuda desde `last_block + 1`.
    - Si no hay cursor y `default_start > 0`, empieza desde `default_start`.
    - Si no hay cursor y `default_start == 0`, arranca desde la cabeza de la cadena
      para no reprocesar todo el histórico.
    """
    state = get_listener_state(db, LISTENER_NAME)
    if state is not None:
        return int(state.last_block) + 1
    if default_start > 0:
        return default_start
    return max(latest - 1, 0)


def _save_cursor(db: Session, last_block: int) -> None:
    upsert_listener_state(db, LISTENER_NAME, last_block)


def _apply_balance_delta(db: Session, wallet: str | None, delta: Decimal) -> None:
    """Reconcilia los saldos de las cuentas del cliente dueño del wallet.

    Actualiza `onchain_balance` con el delta del evento y sincroniza el saldo
    fiat del Core (`balance`) para que ambos reflejen la equivalencia 1:1 entre
    el peso del core y el token on-chain.
    """
    if not wallet:
        return
    customer = get_customer_by_wallet(db, wallet)
    if customer is None:
        return
    for account in db.query(Account).filter(Account.customer_id == customer.customer_id).all():
        account.onchain_balance = (account.onchain_balance or Decimal("0")) + delta
        # El saldo fiat del Core es espejo del saldo on-chain (equivalencia 1:1).
        account.balance = account.onchain_balance


def _classify_transfer(from_addr: str, to_addr: str) -> BlockchainEventType:
    if from_addr == ZERO_ADDRESS:
        return BlockchainEventType.MINT
    if to_addr == ZERO_ADDRESS:
        return BlockchainEventType.BURN
    return BlockchainEventType.TRANSFER


def _process_transfer_log(db: Session, log: Any) -> bool:
    args = log["args"]
    from_addr = args["from"]
    to_addr = args["to"]
    amount = from_token_units(int(args["value"]))
    event_type = _classify_transfer(from_addr, to_addr)
    tx_hash = log["transactionHash"].hex()
    log_index = log["logIndex"]
    block_number = log["blockNumber"]

    is_new = record_event(
        db,
        event_type=event_type,
        tx_hash=tx_hash,
        log_index=log_index,
        block_number=block_number,
        from_address=None if event_type == BlockchainEventType.MINT else from_addr,
        to_address=None if event_type == BlockchainEventType.BURN else to_addr,
        amount=amount,
    )
    if not is_new:
        return False

    if event_type == BlockchainEventType.MINT:
        _apply_balance_delta(db, to_addr, amount)
    elif event_type == BlockchainEventType.BURN:
        _apply_balance_delta(db, from_addr, -amount)
    else:
        _apply_balance_delta(db, from_addr, -amount)
        _apply_balance_delta(db, to_addr, amount)

    logger.info(
        "%s tx=%s block=%s amount=%s from=%s to=%s",
        event_type.value,
        tx_hash,
        block_number,
        amount,
        from_addr,
        to_addr,
    )
    return True


def _fetch_window(adapter: BlockchainAdapter, from_block: int, to_block: int) -> list[Any]:
    return adapter.contract.events.Transfer.get_logs(from_block=from_block, to_block=to_block)


def run_once(adapter: BlockchainAdapter) -> None:
    settings = get_blockchain_settings()
    window = max(1, settings.listener_block_window)
    max_windows = max(1, settings.listener_max_windows_per_tick)

    latest = adapter.w3.eth.block_number

    with transaction_scope() as db:
        cursor = _initial_from_block(db, settings.listener_start_block, latest) - 1

    windows_done = 0
    total_events = 0
    first_from = cursor + 1

    while windows_done < max_windows and cursor < latest:
        from_block = cursor + 1
        to_block = min(latest, from_block + window - 1)
        try:
            logs = _fetch_window(adapter, from_block, to_block)
        except Web3Exception as exc:
            logger.error("fallo consultando logs [%s..%s]: %s", from_block, to_block, exc)
            return

        with transaction_scope() as db:
            for log in logs:
                if _process_transfer_log(db, log):
                    total_events += 1
            _save_cursor(db, to_block)

        cursor = to_block
        windows_done += 1

    if windows_done:
        logger.info(
            "tick procesado windows=%d eventos=%d bloques %s..%s (latest=%s, falta=%s)",
            windows_done,
            total_events,
            first_from,
            cursor,
            latest,
            max(latest - cursor, 0),
        )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    settings = get_blockchain_settings()
    adapter = get_adapter()
    _install_signal_handlers()

    logger.info(
        "listener iniciado contract=%s poll=%ss start=%s",
        adapter.contract_address,
        settings.listener_poll_seconds,
        settings.listener_start_block,
    )

    while not _shutdown:
        try:
            run_once(adapter)
        except Exception:  # noqa: BLE001
            logger.exception("error en iteración del listener, continuando tras pausa")

        # Cuando aún estamos en backfill activo (tick procesó el máximo de ventanas),
        # el siguiente tick puede seguir sin esperar el polling completo.
        poll_seconds = 1 if _is_backfilling(adapter) else settings.listener_poll_seconds
        for _ in range(poll_seconds):
            if _shutdown:
                break
            time.sleep(1)


def _is_backfilling(adapter: BlockchainAdapter) -> bool:
    settings = get_blockchain_settings()
    try:
        latest = adapter.w3.eth.block_number
    except Web3Exception:
        return False
    with transaction_scope() as db:
        state = get_listener_state(db, LISTENER_NAME)
        if state is None:
            return False
        last_block = int(state.last_block)
    gap = latest - last_block
    return gap > settings.listener_block_window * 2


if __name__ == "__main__":
    main()
