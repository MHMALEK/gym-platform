"""Per-subscription auto-renew flag.

Revision ID: i0j1_subscription_auto_renew
Revises: h9i0_manual_payments
"""

import sqlalchemy as sa
from alembic import op

revision = "i0j1_subscription_auto_renew"
down_revision = "h9i0_manual_payments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("client_subscriptions") as batch:
        batch.add_column(sa.Column("auto_renew", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    with op.batch_alter_table("client_subscriptions") as batch:
        batch.drop_column("auto_renew")
