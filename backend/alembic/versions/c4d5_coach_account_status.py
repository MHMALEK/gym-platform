"""Coach account status, so the platform owner can suspend a coach.

Revision ID: c4d5_coach_account_status
Revises: b3c4_enable_rls
"""

import sqlalchemy as sa
from alembic import op

revision = "c4d5_coach_account_status"
down_revision = "b3c4_enable_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("coaches") as batch:
        batch.add_column(
            sa.Column("account_status", sa.String(length=32), nullable=False, server_default="active")
        )


def downgrade() -> None:
    with op.batch_alter_table("coaches") as batch:
        batch.drop_column("account_status")
