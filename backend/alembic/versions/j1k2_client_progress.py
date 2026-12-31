"""client progress entries and private progress photos

Revision ID: j1k2_client_progress
Revises: i0j1_subscription_auto_renew
"""

import sqlalchemy as sa
from alembic import op

revision = "j1k2_client_progress"
down_revision = "i0j1_subscription_auto_renew"
branch_labels = None
depends_on = None

_TABLES = ("client_progress_entries", "client_progress_photos")


def upgrade() -> None:
    op.create_table(
        "client_progress_entries",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("recorded_on", sa.Date(), nullable=False),
        sa.Column("weight_kg", sa.Numeric(5, 2), nullable=True),
        sa.Column("body_fat_pct", sa.Numeric(4, 1), nullable=True),
        sa.Column("chest_cm", sa.Numeric(5, 1), nullable=True),
        sa.Column("waist_cm", sa.Numeric(5, 1), nullable=True),
        sa.Column("hips_cm", sa.Numeric(5, 1), nullable=True),
        sa.Column("arm_cm", sa.Numeric(5, 1), nullable=True),
        sa.Column("thigh_cm", sa.Numeric(5, 1), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_client_progress_entries_client_date", "client_progress_entries", ["client_id", "recorded_on"])
    op.create_table(
        "client_progress_photos",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("taken_on", sa.Date(), nullable=False),
        sa.Column("pose", sa.String(16), nullable=False),
        sa.Column("storage_provider", sa.String(32), nullable=False),
        sa.Column("storage_path", sa.String(255), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_client_progress_photos_client_date", "client_progress_photos", ["client_id", "taken_on"])
    # Supabase exposes public tables to the browser key unless RLS is on (see b3c4_enable_rls).
    if op.get_bind().dialect.name == "postgresql":
        for table in _TABLES:
            op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    op.drop_index("ix_client_progress_photos_client_date", table_name="client_progress_photos")
    op.drop_table("client_progress_photos")
    op.drop_index("ix_client_progress_entries_client_date", table_name="client_progress_entries")
    op.drop_table("client_progress_entries")
