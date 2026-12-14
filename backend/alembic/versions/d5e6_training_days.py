"""Training days on plans and client workout copies, plus the sync fingerprint.

Revision ID: d5e6_training_days
Revises: c4d5_coach_account_status
"""

import sqlalchemy as sa
from alembic import op

revision = "d5e6_training_days"
down_revision = "c4d5_coach_account_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("training_plans") as batch:
        batch.add_column(sa.Column("days_json", sa.Text(), nullable=True))
    # Existing items all land on the first day.
    with op.batch_alter_table("training_plan_items") as batch:
        batch.add_column(sa.Column("day_index", sa.Integer(), nullable=False, server_default="0"))
    with op.batch_alter_table("client_coaching_plans") as batch:
        batch.add_column(sa.Column("workout_days_json", sa.Text(), nullable=True))
        batch.add_column(sa.Column("workout_source_hash", sa.String(length=64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("client_coaching_plans") as batch:
        batch.drop_column("workout_source_hash")
        batch.drop_column("workout_days_json")
    with op.batch_alter_table("training_plan_items") as batch:
        batch.drop_column("day_index")
    with op.batch_alter_table("training_plans") as batch:
        batch.drop_column("days_json")
