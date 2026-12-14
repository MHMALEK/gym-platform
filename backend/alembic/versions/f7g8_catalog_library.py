"""Platform exercise library (~150) and multi-day starter programs.

Revision ID: f7g8_catalog_library
Revises: e6f7_workout_session_title
"""

import sqlalchemy as sa
from alembic import op

revision = "f7g8_catalog_library"
down_revision = "e6f7_workout_session_title"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("training_plans") as batch:
        batch.add_column(sa.Column("catalog_code", sa.String(length=64), nullable=True))
        batch.create_index("ix_training_plans_catalog_code", ["catalog_code"])

    from app.services.catalog_seed import seed_catalog

    seed_catalog(op.get_bind())


def downgrade() -> None:
    with op.batch_alter_table("training_plans") as batch:
        batch.drop_index("ix_training_plans_catalog_code")
        batch.drop_column("catalog_code")
