"""Self-seeding demo database for throwaway deployments (e.g. the public demo on Vercel).

With DEMO_AUTO_SEED=true and a SQLite DATABASE_URL, the first process to start on an
instance runs the migrations and loads the demo workspace. On Vercel the database
lives in /tmp, so it resets whenever an instance is recycled.
"""

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings

_BACKEND_ROOT = Path(__file__).resolve().parents[2]


def demo_config_errors() -> list[str]:
    if not settings.demo_auto_seed:
        return []
    errors: list[str] = []
    if settings.is_production:
        errors.append("DEMO_AUTO_SEED must not be used with ENVIRONMENT=production")
    if not settings.database_url.startswith("sqlite"):
        errors.append("DEMO_AUTO_SEED only runs against a SQLite DATABASE_URL")
    if not settings.dev_bypass_auth:
        errors.append("DEMO_AUTO_SEED needs DEV_BYPASS_AUTH=true (visitors sign in as the demo coach)")
    return errors


def _migrate() -> None:
    cfg = Config(str(_BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_BACKEND_ROOT / "alembic"))
    command.upgrade(cfg, "head")


async def _is_seeded() -> bool:
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            if not await conn.run_sync(lambda c: inspect(c).has_table("coaches")):
                return False
            found = await conn.execute(
                text("SELECT 1 FROM coaches WHERE auth_uid = :uid"), {"uid": settings.dev_coach_uid}
            )
            return found.first() is not None
    finally:
        await engine.dispose()


async def _seed() -> None:
    from app.services.demo_seed import ensure_dev_coach, seed_coach_demo_data

    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            coach = await ensure_dev_coach(db)
            await db.commit()
            await db.refresh(coach)
            await seed_coach_demo_data(db, coach)
    finally:
        await engine.dispose()


def bootstrap_demo_database() -> bool:
    """Migrate and seed once per fresh database. Returns True if it seeded."""
    if not settings.demo_auto_seed:
        return False
    errors = demo_config_errors()
    if errors:
        raise RuntimeError("; ".join(errors))
    if asyncio.run(_is_seeded()):
        return False
    _migrate()
    asyncio.run(_seed())
    return True
