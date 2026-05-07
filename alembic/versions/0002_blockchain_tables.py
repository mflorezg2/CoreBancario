"""add blockchain support"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "customers",
        sa.Column("wallet_address", sa.String(length=42), nullable=True, unique=True),
    )

    op.add_column(
        "accounts",
        sa.Column("onchain_balance", sa.Numeric(36, 18), nullable=False, server_default="0"),
    )

    op.add_column("transactions", sa.Column("tx_hash", sa.String(length=66), nullable=True))
    op.create_index("ix_transactions_tx_hash", "transactions", ["tx_hash"], unique=False)

    op.execute("DROP TYPE IF EXISTS blockchaineventtype CASCADE")
    event_type_enum = sa.Enum("MINT", "BURN", "TRANSFER", name="blockchaineventtype")

    op.create_table(
        "blockchain_events",
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("uuid_generate_v4()"),
        ),
        sa.Column("event_type", event_type_enum, nullable=False),
        sa.Column("tx_hash", sa.String(length=66), nullable=False),
        sa.Column("log_index", sa.Integer(), nullable=False),
        sa.Column("block_number", sa.BigInteger(), nullable=False),
        sa.Column("from_address", sa.String(length=42), nullable=True),
        sa.Column("to_address", sa.String(length=42), nullable=True),
        sa.Column("amount", sa.Numeric(36, 18), nullable=False),
        sa.Column("processed_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tx_hash", "log_index", name="uq_blockchain_event_tx_log"),
    )
    op.create_index("ix_blockchain_events_block", "blockchain_events", ["block_number"])
    op.create_index("ix_blockchain_events_from", "blockchain_events", ["from_address"])
    op.create_index("ix_blockchain_events_to", "blockchain_events", ["to_address"])

    op.create_table(
        "listener_state",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("last_block", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("listener_state")
    op.drop_index("ix_blockchain_events_to", table_name="blockchain_events")
    op.drop_index("ix_blockchain_events_from", table_name="blockchain_events")
    op.drop_index("ix_blockchain_events_block", table_name="blockchain_events")
    op.drop_table("blockchain_events")
    sa.Enum(name="blockchaineventtype").drop(op.get_bind(), checkfirst=True)

    op.drop_index("ix_transactions_tx_hash", table_name="transactions")
    op.drop_column("transactions", "tx_hash")

    op.drop_column("accounts", "onchain_balance")

    op.drop_column("customers", "wallet_address")
