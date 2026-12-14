"""Load the platform exercise library, starter programs and nutrition templates into DATABASE_URL.

Safe to run repeatedly; the f7g8 migration runs the same seed.

    python -m scripts.seed_catalog
"""

import asyncio

from app.core.database import engine
from app.services.catalog_seed import seed_catalog, seed_nutrition


async def main() -> None:
    async with engine.begin() as conn:
        result = await conn.run_sync(seed_catalog)
        templates = await conn.run_sync(seed_nutrition)
    print(f"Seeded {result['exercises']} exercises, {result['programs']} programs and {templates} nutrition templates.")


if __name__ == "__main__":
    asyncio.run(main())
