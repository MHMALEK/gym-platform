"""A client's copy of their workout: normalising writes, reading it back, and
applying an assigned training plan (and detecting per-client edits since)."""

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.client_coaching_plan import ClientCoachingPlan
from app.models.exercise import Exercise
from app.models.nutrition_template import NutritionTemplate
from app.models.training_plan import TrainingPlan
from app.schemas.client import ClientCoachingPlanRead, ClientWorkoutItemRead, ClientWorkoutItemWrite
from app.schemas.exercise import exercise_to_read
from app.schemas.workout_days import PlanDay, complete_days, days_to_json, parse_days_json
from app.services.diet_meals_json import parse_diet_meals_raw, parse_targets_raw
from app.services.exercise_muscles import EXERCISE_DETAIL_LOADERS
from app.services.workout_blocks import block_sequences_for_ordered_items, inject_block_sequences_into_item_dicts


def parse_workout_items_raw(raw: str | None) -> list[dict]:
    if not raw or not str(raw).strip():
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    return [x for x in data if isinstance(x, dict)]


def workout_items_to_json(items: list[ClientWorkoutItemWrite]) -> str:
    """Canonical storage form: ordered by day then position, sort_order renumbered."""
    ordered = sorted(items, key=lambda z: (z.day_index, z.sort_order))
    normalized: list[dict] = []
    for idx, it in enumerate(ordered):
        d = it.model_dump()
        d["sort_order"] = idx
        normalized.append(d)
    inject_block_sequences_into_item_dicts(normalized)
    return json.dumps(normalized)


def workout_fingerprint(row: ClientCoachingPlan) -> str:
    parts = [row.workout_items_json or "", row.workout_days_json or "", row.workout_rich_html or "", row.program_venue or ""]
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def edited_since_assignment(row: ClientCoachingPlan) -> bool:
    # No fingerprint (assigned before syncing existed) counts as edited, so a sync
    # never silently overwrites a copy we cannot vouch for.
    return row.workout_source_hash != workout_fingerprint(row)


async def enrich_workout_items(db: AsyncSession, raw: str | None) -> list[ClientWorkoutItemRead]:
    validated: list[ClientWorkoutItemWrite] = []
    for row in parse_workout_items_raw(raw):
        try:
            validated.append(ClientWorkoutItemWrite.model_validate(row))
        except ValueError:
            continue
    ids = list({x.exercise_id for x in validated})
    exercises: dict[int, Exercise] = {}
    if ids:
        result = await db.execute(select(Exercise).options(*EXERCISE_DETAIL_LOADERS).where(Exercise.id.in_(ids)))
        exercises = {ex.id: ex for ex in result.scalars().all()}
    seqs = block_sequences_for_ordered_items(validated)
    return [
        ClientWorkoutItemRead(
            **x.model_dump(),
            exercise_name=exercises[x.exercise_id].name if x.exercise_id in exercises else None,
            exercise=exercise_to_read(exercises[x.exercise_id]) if x.exercise_id in exercises else None,
            block_sequence=sq,
        )
        for x, sq in zip(validated, seqs)
    ]


async def coaching_plan_read(db: AsyncSession, row: ClientCoachingPlan | None) -> ClientCoachingPlanRead:
    if row is None:
        return ClientCoachingPlanRead()
    items = await enrich_workout_items(db, row.workout_items_json)
    days = parse_days_json(row.workout_days_json)
    pv = row.program_venue if row.program_venue in ("mixed", "home", "commercial_gym") else "mixed"
    template_notes = None
    if row.assigned_nutrition_template_id is not None:
        template_notes = (
            await db.execute(
                select(NutritionTemplate.notes_plan).where(NutritionTemplate.id == row.assigned_nutrition_template_id)
            )
        ).scalar_one_or_none()
    return ClientCoachingPlanRead(
        workout_plan=row.workout_plan,
        workout_rich_html=row.workout_rich_html,
        program_venue=pv,  # type: ignore[arg-type]
        diet_plan=row.diet_plan,
        diet_meals=parse_diet_meals_raw(row.diet_meals_json),
        diet_targets=parse_targets_raw(row.diet_targets_json),
        diet_template_notes=template_notes,
        workout_items=items,
        workout_days=complete_days(days, (it.day_index for it in items)) if items or days else [],
        updated_at=row.updated_at,
        assigned_training_plan_id=row.assigned_training_plan_id,
        assigned_nutrition_template_id=row.assigned_nutrition_template_id,
    )


def apply_plan(row: ClientCoachingPlan, plan: TrainingPlan) -> None:
    """Copy the plan's workout into the client's plan (items must be loaded)."""
    items = [
        ClientWorkoutItemWrite(
            exercise_id=it.exercise_id,
            sort_order=it.sort_order,
            day_index=it.day_index,
            sets=it.sets,
            reps=it.reps,
            duration_sec=it.duration_sec,
            rest_sec=it.rest_sec,
            weight_kg=it.weight_kg,
            rpe=it.rpe,
            tempo=it.tempo,
            notes=it.notes,
            block_id=it.block_id,
            block_type=it.block_type,
            row_type=it.row_type,
            exercise_instance_id=it.exercise_instance_id,
        )
        for it in plan.items
    ]
    days: list[PlanDay] = plan.days
    row.workout_items_json = workout_items_to_json(items) if items else None
    row.workout_days_json = days_to_json(days) if items else None
    row.workout_rich_html = plan.workout_rich_html
    row.program_venue = plan.venue_type if plan.venue_type in ("mixed", "home", "commercial_gym") else "mixed"
    row.assigned_training_plan_id = plan.id
    row.workout_source_hash = workout_fingerprint(row)
