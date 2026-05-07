"""create core tables"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS \"uuid-ossp\"")

    op.execute("DROP TYPE IF EXISTS customerstatus CASCADE")
    op.execute("DROP TYPE IF EXISTS accountstatus CASCADE")
    op.execute("DROP TYPE IF EXISTS transactiontype CASCADE")
    op.execute("DROP TYPE IF EXISTS transactionstatus CASCADE")
    op.execute("DROP TYPE IF EXISTS entrydirection CASCADE")

    customer_status_enum = sa.Enum("ACTIVE", "BLOCKED", name="customerstatus")
    account_status_enum = sa.Enum("ACTIVE", "FROZEN", "CLOSED", name="accountstatus")
    transaction_type_enum = sa.Enum("DEPOSIT", "WITHDRAWAL", "TRANSFER", name="transactiontype")
    transaction_status_enum = sa.Enum("REQUESTED", "POSTED", "REJECTED", name="transactionstatus")
    entry_direction_enum = sa.Enum("DEBIT", "CREDIT", name="entrydirection")

    op.create_table(
        "customers",
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("document_number", sa.String(length=50), nullable=False, unique=True),
        sa.Column("status", customer_status_enum, nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "accounts",
        sa.Column("account_id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customers.customer_id"), nullable=False),
        sa.Column("account_number", sa.String(length=34), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="COP"),
        sa.Column("status", account_status_enum, nullable=False, server_default="ACTIVE"),
        sa.Column("balance", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("account_number", name="uq_account_account_number"),
    )
    op.create_check_constraint("ck_account_balance_non_negative", "accounts", "balance >= 0")

    op.create_table(
        "transactions",
        sa.Column("transaction_id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("type", transaction_type_enum, nullable=False),
        sa.Column("status", transaction_status_enum, nullable=False, server_default="REQUESTED"),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("reference", sa.String(length=64), nullable=False),
        sa.Column("requested_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("posted_at", sa.DateTime(), nullable=True),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("source_account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("accounts.account_id"), nullable=True),
        sa.Column("destination_account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("accounts.account_id"), nullable=True),
        sa.UniqueConstraint("reference", name="uq_transaction_reference"),
    )

    op.create_index("ix_accounts_customer_id", "accounts", ["customer_id"])

    op.create_table(
        "transaction_entries",
        sa.Column("entry_id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("transaction_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("transactions.transaction_id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("accounts.account_id"), nullable=False),
        sa.Column("direction", entry_direction_enum, nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("balance_before", sa.Numeric(18, 2), nullable=False),
        sa.Column("balance_after", sa.Numeric(18, 2), nullable=False),
    )


def downgrade() -> None:
    op.drop_index("ix_accounts_customer_id", table_name="accounts")
    op.drop_table("transaction_entries")
    op.drop_table("transactions")
    op.drop_table("accounts")
    op.drop_table("customers")

    entry_direction_enum = sa.Enum(name="entrydirection")
    transaction_status_enum = sa.Enum(name="transactionstatus")
    transaction_type_enum = sa.Enum(name="transactiontype")
    account_status_enum = sa.Enum(name="accountstatus")
    customer_status_enum = sa.Enum(name="customerstatus")

    entry_direction_enum.drop(op.get_bind(), checkfirst=True)
    transaction_status_enum.drop(op.get_bind(), checkfirst=True)
    transaction_type_enum.drop(op.get_bind(), checkfirst=True)
    account_status_enum.drop(op.get_bind(), checkfirst=True)
    customer_status_enum.drop(op.get_bind(), checkfirst=True)
