"""Nutrition targets, platform template codes, refreshed and extra templates.

Revision ID: g8h9_nutrition_targets
Revises: f7g8_catalog_library
"""

import sqlalchemy as sa
from alembic import op

revision = "g8h9_nutrition_targets"
down_revision = "f7g8_catalog_library"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("nutrition_templates") as batch:
        batch.add_column(sa.Column("targets_json", sa.Text(), nullable=True))
        batch.add_column(sa.Column("catalog_code", sa.String(length=64), nullable=True))
        batch.create_index("ix_nutrition_templates_catalog_code", ["catalog_code"])
    with op.batch_alter_table("client_coaching_plans") as batch:
        batch.add_column(sa.Column("diet_targets_json", sa.Text(), nullable=True))

    from app.services.catalog_seed import seed_nutrition

    seed_nutrition(op.get_bind())


def downgrade() -> None:
    with op.batch_alter_table("client_coaching_plans") as batch:
        batch.drop_column("diet_targets_json")
    with op.batch_alter_table("nutrition_templates") as batch:
        batch.drop_index("ix_nutrition_templates_catalog_code")
        batch.drop_column("catalog_code")
        batch.drop_column("targets_json")
