"""add whatsapp fields to customers"""

from alembic import op
import sqlalchemy as sa


revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "customers",
        sa.Column("phone_number", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "customers",
        sa.Column("whatsapp_pin_hash", sa.String(length=255), nullable=True),
    )
    op.create_unique_constraint("uq_customers_phone_number", "customers", ["phone_number"])
    op.create_index("ix_customers_phone_number", "customers", ["phone_number"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_customers_phone_number", table_name="customers")
    op.drop_constraint("uq_customers_phone_number", "customers", type_="unique")
    op.drop_column("customers", "whatsapp_pin_hash")
    op.drop_column("customers", "phone_number")
