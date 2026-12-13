"""Enable row level security on every table in the public schema (Postgres only).

Supabase serves the public schema over its REST API to anyone holding the anon key,
which ships in the browser bundle. With RLS on and no policies, that API sees
nothing; the backend connects as the table owner and is unaffected.

New tables need the same: ALTER TABLE ... ENABLE ROW LEVEL SECURITY in their migration.

Revision ID: b3c4_enable_rls
Revises: a2b3_rename_firebase_uid_to_auth_uid
"""

from alembic import op

revision = "b3c4_enable_rls"
down_revision = "a2b3_rename_firebase_uid_to_auth_uid"
branch_labels = None
depends_on = None


def _set_rls(enabled: bool) -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    action = "ENABLE" if enabled else "DISABLE"
    rows = bind.exec_driver_sql(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
    ).fetchall()
    for (table,) in rows:
        op.execute(f'ALTER TABLE public."{table}" {action} ROW LEVEL SECURITY')


def upgrade() -> None:
    _set_rls(True)


def downgrade() -> None:
    _set_rls(False)
