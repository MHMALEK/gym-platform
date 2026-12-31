"""Daily cap on paid AI requests per coach.

Sign-up is open and the platform owner pays for the AI provider, so each coach gets a fixed
number of requests per UTC day. The assistant chat and plan drafts share one allowance. The
dashboard digest has its own, because the web app requests it every time a dashboard opens.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.coach_ai_usage import CoachAIUsage

ASSISTANT = "assistant"
DIGEST = "digest"


class AIDailyLimitError(RuntimeError):
    """The coach used up today's allowance: endpoints answer 429 with ``str(self)``."""

    def __init__(self, limit: int, locale: str | None = None) -> None:
        if (locale or "").strip().lower().startswith("fa"):
            message = f"سقف روزانه‌ی هوش مصنوعی ({limit} درخواست) تمام شده است. فردا دوباره امتحان کنید."
        else:
            message = f"You have used all {limit} AI requests for today. Please try again tomorrow."
        super().__init__(message)


async def use_ai_request(db: AsyncSession, coach_id: int, kind: str, locale: str | None = None) -> None:
    """Count one request, or raise AIDailyLimitError. Call it just before the first provider call.

    One conditional upsert, so parallel requests cannot pass the limit. Committed right away: the
    provider call that follows can take a minute and must not hold the row lock. A request that
    then fails still counts, because the provider may have charged for it.
    """
    limit = settings.ai_daily_digest_limit if kind == DIGEST else settings.ai_daily_request_limit
    if limit <= 0:
        return
    insert = postgresql.insert if db.get_bind().dialect.name == "postgresql" else sqlite.insert
    stmt = (
        insert(CoachAIUsage)
        .values(coach_id=coach_id, day=datetime.now(tz=UTC).date(), kind=kind, requests=1)
        .on_conflict_do_update(
            index_elements=["coach_id", "day", "kind"],
            set_={"requests": CoachAIUsage.requests + 1},
            where=CoachAIUsage.requests < limit,
        )
        .returning(CoachAIUsage.requests)
    )
    counted = (await db.execute(stmt)).scalar_one_or_none()
    await db.commit()
    if counted is None:
        raise AIDailyLimitError(limit, locale)
