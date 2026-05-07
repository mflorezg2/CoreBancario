from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.enums import BlockchainEventType
from app.models.blockchain_event import BlockchainEvent
from app.models.customer import Customer
from app.models.listener_state import ListenerState


def get_customer_by_wallet(db: Session, wallet_address: str) -> Optional[Customer]:
    stmt = select(Customer).where(Customer.wallet_address == wallet_address)
    return db.execute(stmt).scalar_one_or_none()


def get_listener_state(db: Session, name: str) -> Optional[ListenerState]:
    return db.get(ListenerState, name)


def upsert_listener_state(db: Session, name: str, last_block: int) -> ListenerState:
    state = db.get(ListenerState, name)
    if state is None:
        state = ListenerState(name=name, last_block=last_block)
        db.add(state)
    else:
        state.last_block = last_block
    db.flush()
    return state


def record_event(
    db: Session,
    *,
    event_type: BlockchainEventType,
    tx_hash: str,
    log_index: int,
    block_number: int,
    from_address: Optional[str],
    to_address: Optional[str],
    amount: Decimal,
) -> bool:
    """Inserta un evento; retorna True si fue nuevo, False si ya existía."""
    stmt = (
        pg_insert(BlockchainEvent)
        .values(
            event_type=event_type,
            tx_hash=tx_hash,
            log_index=log_index,
            block_number=block_number,
            from_address=from_address,
            to_address=to_address,
            amount=amount,
        )
        .on_conflict_do_nothing(constraint="uq_blockchain_event_tx_log")
        .returning(BlockchainEvent.event_id)
    )
    result = db.execute(stmt).scalar_one_or_none()
    return result is not None
