"""Platform owner tool: suspend or reactivate a coach (and with it, their clients' portal access).

    DATABASE_URL=... python scripts/coach_status.py coach@example.com suspend
    DATABASE_URL=... python scripts/coach_status.py coach@example.com activate
    DATABASE_URL=... python scripts/coach_status.py coach@example.com          # show
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import func, select  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.coach import Coach  # noqa: E402

ACTIONS = {"suspend": "suspended", "activate": "active"}


async def main(email: str, action: str | None) -> int:
    async with AsyncSessionLocal() as db:
        coach = (
            await db.execute(select(Coach).where(func.lower(Coach.email) == email.strip().lower()))
        ).scalar_one_or_none()
        if coach is None:
            print(f"No coach with email {email}")
            return 1
        if action:
            coach.account_status = ACTIONS[action]
            await db.commit()
        print(f"{coach.name} (id {coach.id}): {coach.account_status}")
        return 0


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] not in ACTIONS):
        print(__doc__)
        sys.exit(2)
    sys.exit(asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else None)))
