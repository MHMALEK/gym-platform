"""Load the platform exercise library and starter programs into DATABASE_URL.

Safe to run repeatedly; the f7g8 migration runs the same seed.

    python -m scripts.seed_catalog
"""

import asyncio

from app.core.database import engine
from app.services.catalog_seed import seed_catalog


async def main() -> None:
    async with engine.begin() as conn:
        result = await conn.run_sync(seed_catalog)
    print(f"Seeded {result['exercises']} exercises and {result['programs']} programs.")


if __name__ == "__main__":
    asyncio.run(main())
