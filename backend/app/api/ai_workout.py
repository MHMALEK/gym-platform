from fastapi import APIRouter

from app.api.deps import CurrentCoach, DbSession
from app.schemas.ai_workout import TrainingPlanDraftRequest, TrainingPlanDraftResponse
from app.services.ai_client import ai_http_error
from app.services.ai_workout_draft import generate_training_plan_draft

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post("/training-plan-draft", response_model=TrainingPlanDraftResponse)
async def post_training_plan_draft(
    body: TrainingPlanDraftRequest,
    coach: CurrentCoach,
    db: DbSession,
):
    try:
        return await generate_training_plan_draft(db, coach, body)
    except Exception as e:
        raise ai_http_error(e) from e
