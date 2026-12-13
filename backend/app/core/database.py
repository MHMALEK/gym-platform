from collections.abc import AsyncGenerator
from urllib.parse import urlsplit

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings


def postgres_engine_kwargs(url: str) -> dict:
    """Connection settings for Postgres, shared by the app and Alembic.

    TLS is required except for local servers (CI service container, local dev).
    The Supabase pooler runs in transaction mode, so prepared statements must not be cached.
    """
    if not url.startswith("postgresql"):
        return {}
    host = urlsplit(url).hostname or ""
    connect_args: dict = {}
    if host not in {"localhost", "127.0.0.1", "::1"}:
        connect_args["ssl"] = "require"
    if "pooler.supabase.com" in host:
        connect_args["statement_cache_size"] = 0
    return {"poolclass": NullPool, "connect_args": connect_args}


engine = create_async_engine(
    settings.database_url,
    echo=False,
    **postgres_engine_kwargs(settings.database_url),
)


@event.listens_for(engine.sync_engine, "connect")
def _sqlite_enable_foreign_keys(dbapi_connection, _connection_record) -> None:
    # Use engine dialect: Pool's connection_record is not guaranteed to expose `.dialect` (SQLAlchemy 2.x).
    if engine.sync_engine.dialect.name != "sqlite":
        return
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
