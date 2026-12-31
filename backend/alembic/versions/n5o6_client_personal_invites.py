"""Personal invite link per client, and which account is connected.

Revision ID: n5o6_client_personal_invites
Revises: l3m4_coach_ai_usage
"""

import sqlalchemy as sa
from alembic import op

revision = "n5o6_client_personal_invites"
down_revision = "l3m4_coach_ai_usage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("clients", sa.Column("auth_email", sa.String(length=255), nullable=True))
    op.add_column("clients", sa.Column("invite_code", sa.String(length=32), nullable=True))
    op.add_column("clients", sa.Column("invite_expires_at", sa.DateTime(), nullable=True))
    op.create_index("ix_clients_invite_code", "clients", ["invite_code"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_clients_invite_code", table_name="clients")
    op.drop_column("clients", "invite_expires_at")
    op.drop_column("clients", "invite_code")
    op.drop_column("clients", "auth_email")
