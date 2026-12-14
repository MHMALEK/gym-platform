"""Manual payment recording and coach payment settings.

Revision ID: h9i0_manual_payments
Revises: g8h9_nutrition_targets
"""

import sqlalchemy as sa
from alembic import op

revision = "h9i0_manual_payments"
down_revision = "g8h9_nutrition_targets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("invoices") as batch:
        batch.add_column(sa.Column("payment_method", sa.String(length=32), nullable=True))
        batch.add_column(sa.Column("payment_reference", sa.String(length=128), nullable=True))
        batch.add_column(sa.Column("payment_note", sa.Text(), nullable=True))
    with op.batch_alter_table("coaches") as batch:
        batch.add_column(sa.Column("payment_instructions", sa.Text(), nullable=True))
        batch.add_column(sa.Column("default_currency", sa.String(length=8), nullable=False, server_default="USD"))
    # Paid date must not outlive a revert: older rows could be pending with a stale paid_at.
    op.execute("UPDATE invoices SET paid_at = NULL WHERE status <> 'paid'")


def downgrade() -> None:
    with op.batch_alter_table("coaches") as batch:
        batch.drop_column("default_currency")
        batch.drop_column("payment_instructions")
    with op.batch_alter_table("invoices") as batch:
        batch.drop_column("payment_note")
        batch.drop_column("payment_reference")
        batch.drop_column("payment_method")
