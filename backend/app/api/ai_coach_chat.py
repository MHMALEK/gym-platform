from fastapi import APIRouter

from app.api.deps import CurrentCoach, DbSession
from app.schemas.ai_coach_chat import CoachChatRequest, CoachChatResponse
from app.services.ai_client import ai_http_error
from app.services.ai_coach_chat import run_coach_chat

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post("/coach-chat", response_model=CoachChatResponse)
async def post_coach_chat(body: CoachChatRequest, coach: CurrentCoach, db: DbSession):
    msgs = [{"role": m.role, "content": m.content.strip()} for m in body.messages]
    ctx = body.context.strip() if body.context else None
    loc = (body.locale or "").strip() or None
    try:
        text = await run_coach_chat(db, coach, msgs, optional_context=ctx, locale=loc)
    except Exception as e:
        raise ai_http_error(e) from e
    return CoachChatResponse(message=text)
