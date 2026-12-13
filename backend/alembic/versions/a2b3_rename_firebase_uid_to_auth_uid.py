"""coaches/clients: rename firebase_uid to auth_uid (Supabase Auth user id)

Revision ID: a2b3_rename_firebase_uid_to_auth_uid
Revises: z1a2_coach_public_site
Create Date: 2026-12-13

"""
from typing import Sequence, Union

from alembic import op


revision: str = "a2b3_rename_firebase_uid_to_auth_uid"
down_revision: Union[str, None] = "z1a2_coach_public_site"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = ("coaches", "clients")


def _rename(old: str, new: str) -> None:
    for table in _TABLES:
        # SQLite batch mode can't index a column renamed in the same batch.
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_{old}")
            batch.alter_column(old, new_column_name=new)
        with op.batch_alter_table(table) as batch:
            batch.create_index(f"ix_{table}_{new}", [new], unique=True)


def upgrade() -> None:
    _rename("firebase_uid", "auth_uid")


def downgrade() -> None:
    _rename("auth_uid", "firebase_uid")
