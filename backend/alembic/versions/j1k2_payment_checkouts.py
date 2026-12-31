"""Online payment attempts, and room for rial-sized invoice amounts.

Revision ID: j1k2_payment_checkouts
Revises: i0j1_subscription_auto_renew
"""

import sqlalchemy as sa
from alembic import op

revision = "j1k2_payment_checkouts"
down_revision = "i0j1_subscription_auto_renew"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "payment_checkouts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("external_id", sa.String(length=255), nullable=False),
        sa.Column("checkout_url", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("payment_id", sa.String(length=255), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("provider", "external_id", name="uq_payment_checkouts_provider_external_id"),
    )
    op.create_index("ix_payment_checkouts_invoice_id", "payment_checkouts", ["invoice_id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute('ALTER TABLE public."payment_checkouts" ENABLE ROW LEVEL SECURITY')
        # Numeric(10, 2) stops at 99,999,999.99, which is a small invoice in rial.
        op.alter_column("invoices", "amount", type_=sa.Numeric(14, 2), existing_type=sa.Numeric(10, 2))


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.alter_column("invoices", "amount", type_=sa.Numeric(10, 2), existing_type=sa.Numeric(14, 2))
    op.drop_index("ix_payment_checkouts_invoice_id", table_name="payment_checkouts")
    op.drop_table("payment_checkouts")
