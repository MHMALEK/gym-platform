"""Title of the program day a client logged.

Revision ID: e6f7_workout_session_title
Revises: d5e6_training_days
"""

import sqlalchemy as sa
from alembic import op

revision = "e6f7_workout_session_title"
down_revision = "d5e6_training_days"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("client_workout_sessions") as batch:
        batch.add_column(sa.Column("title", sa.String(length=120), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("client_workout_sessions") as batch:
        batch.drop_column("title")
