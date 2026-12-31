"""Client phones for push notifications, and which invoice reminder was sent last.

Revision ID: k2l3_push_notifications
Revises: j1k2_payment_checkouts
"""

import sqlalchemy as sa
from alembic import op

revision = "k2l3_push_notifications"
down_revision = "j1k2_payment_checkouts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_device_tokens",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token", sa.String(length=512), nullable=False),
        sa.Column("platform", sa.String(length=64), nullable=True),
        sa.Column("last_ticket_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_client_device_tokens_client_id", "client_device_tokens", ["client_id"])
    op.create_index("ix_client_device_tokens_token", "client_device_tokens", ["token"])
    # Supabase exposes public tables to the browser key unless RLS is on (see b3c4_enable_rls).
    if op.get_bind().dialect.name == "postgresql":
        op.execute('ALTER TABLE public."client_device_tokens" ENABLE ROW LEVEL SECURITY')
    op.add_column("coach_device_tokens", sa.Column("last_ticket_id", sa.String(length=64), nullable=True))
    op.add_column("invoices", sa.Column("reminder_mark", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("invoices", "reminder_mark")
    op.drop_column("coach_device_tokens", "last_ticket_id")
    op.drop_index("ix_client_device_tokens_token", table_name="client_device_tokens")
    op.drop_index("ix_client_device_tokens_client_id", table_name="client_device_tokens")
    op.drop_table("client_device_tokens")
