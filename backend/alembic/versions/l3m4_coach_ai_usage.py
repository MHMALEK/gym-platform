"""Daily AI request counter per coach.

Revision ID: l3m4_coach_ai_usage
Revises: k2l3_push_notifications
"""

import sqlalchemy as sa
from alembic import op

revision = "l3m4_coach_ai_usage"
down_revision = "k2l3_push_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "coach_ai_usage",
        sa.Column("coach_id", sa.Integer(), sa.ForeignKey("coaches.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("kind", sa.String(length=16), primary_key=True),
        sa.Column("requests", sa.Integer(), nullable=False),
    )
    # Supabase exposes public tables to the browser key unless RLS is on (see b3c4_enable_rls).
    if op.get_bind().dialect.name == "postgresql":
        op.execute('ALTER TABLE public."coach_ai_usage" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.drop_table("coach_ai_usage")
