"""Platform exercise library and starter programs, loaded from app/data.

Idempotent: exercises upsert by (external_source, code), programs by catalog_code.
Written against plain table constructs so data migrations keep working as models change.
Never touches coach-owned rows (coach_id is set on every copy a coach makes).
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus

import sqlalchemy as sa
from sqlalchemy.engine import Connection

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SOURCE = "platform_library"
LICENSE = "original"

# The first catalog (migration 7a2b) had five unnamed rows; adopt them so plans that use them keep working.
LEGACY_NAMES = {
    "Squat": "back_squat",
    "Deadlift": "conventional_deadlift",
    "Bench press": "barbell_bench_press",
    "Plank": "plank",
    "Push-up": "push_up",
}
LEGACY_PLAN_NAME = "Starter full body"

exercises_t = sa.table(
    "exercises",
    sa.column("id"),
    sa.column("coach_id"),
    sa.column("name"),
    sa.column("description"),
    sa.column("category"),
    sa.column("equipment"),
    sa.column("venue_type"),
    sa.column("tips"),
    sa.column("common_mistakes"),
    sa.column("correct_form_cues"),
    sa.column("external_source"),
    sa.column("external_id"),
    sa.column("difficulty"),
    sa.column("exercise_type"),
    sa.column("body_parts"),
    sa.column("secondary_muscles"),
    sa.column("instructions"),
    sa.column("setup_notes"),
    sa.column("safety_notes"),
    sa.column("license_status"),
    sa.column("created_at"),
    sa.column("updated_at"),
)
muscle_groups_t = sa.table("muscle_groups", sa.column("id"), sa.column("code"), sa.column("label"))
exercise_muscles_t = sa.table(
    "exercise_muscle_groups", sa.column("exercise_id"), sa.column("muscle_group_id"), sa.column("sort_order")
)
video_links_t = sa.table(
    "exercise_video_links",
    sa.column("exercise_id"),
    sa.column("provider"),
    sa.column("url"),
    sa.column("title"),
    sa.column("sort_order"),
    sa.column("source"),
    sa.column("created_at"),
    sa.column("updated_at"),
)
plans_t = sa.table(
    "training_plans",
    sa.column("id"),
    sa.column("coach_id"),
    sa.column("name"),
    sa.column("description"),
    sa.column("venue_type"),
    sa.column("days_json"),
    sa.column("catalog_code"),
    sa.column("source_catalog_plan_id"),
    sa.column("created_at"),
    sa.column("updated_at"),
)
plan_items_t = sa.table(
    "training_plan_items",
    sa.column("training_plan_id"),
    sa.column("exercise_id"),
    sa.column("sort_order"),
    sa.column("day_index"),
    sa.column("sets"),
    sa.column("reps"),
    sa.column("duration_sec"),
    sa.column("rest_sec"),
    sa.column("notes"),
    sa.column("row_type"),
    sa.column("created_at"),
    sa.column("updated_at"),
)


def load_exercises() -> list[dict]:
    return json.loads((DATA_DIR / "exercises.json").read_text(encoding="utf-8"))


def load_programs() -> list[dict]:
    return json.loads((DATA_DIR / "programs.json").read_text(encoding="utf-8"))


def video_search_url(query: str) -> str:
    return f"https://www.youtube.com/results?search_query={quote_plus(query)}"


def seed_catalog(conn: Connection) -> dict[str, int]:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    muscles = {code: (mid, label) for mid, code, label in conn.execute(sa.select(muscle_groups_t.c.id, muscle_groups_t.c.code, muscle_groups_t.c.label))}
    ids = _seed_exercises(conn, now, muscles)
    plans = _seed_programs(conn, now, ids)
    _retire_legacy_plan(conn)
    return {"exercises": len(ids), "programs": plans}


def _seed_exercises(conn: Connection, now: datetime, muscles: dict) -> dict[str, int]:
    t = exercises_t
    ids: dict[str, int] = {}
    for ex in load_exercises():
        code = ex["code"]
        values = {
            "name": ex["name"],
            "description": ex.get("description"),
            "category": ex.get("category"),
            "equipment": ex.get("equipment"),
            "venue_type": ex.get("venue_type", "both"),
            "tips": ex.get("tips"),
            "common_mistakes": ex.get("common_mistakes"),
            "correct_form_cues": ex.get("correct_form_cues"),
            "difficulty": ex.get("difficulty"),
            "exercise_type": ex.get("exercise_type"),
            "body_parts": json.dumps([muscles[m][1] for m in ex.get("primary_muscles", []) if m in muscles]),
            "secondary_muscles": json.dumps([muscles[m][1] for m in ex.get("secondary_muscles", []) if m in muscles]),
            "instructions": json.dumps(ex.get("instructions", [])),
            "setup_notes": ex.get("setup_notes"),
            "safety_notes": ex.get("safety_notes"),
            "external_source": SOURCE,
            "external_id": code,
            "license_status": LICENSE,
            "updated_at": now,
        }
        ex_id = conn.execute(
            sa.select(t.c.id).where(t.c.coach_id.is_(None), t.c.external_source == SOURCE, t.c.external_id == code)
        ).scalar()
        if ex_id is None:
            legacy = [n for n, c in LEGACY_NAMES.items() if c == code]
            if legacy:
                ex_id = conn.execute(
                    sa.select(t.c.id)
                    .where(t.c.coach_id.is_(None), t.c.external_id.is_(None), t.c.name == legacy[0])
                    .limit(1)
                ).scalar()
        if ex_id is None:
            ex_id = conn.execute(
                sa.insert(t).values(coach_id=None, created_at=now, **values).returning(t.c.id)
            ).scalar_one()
        else:
            conn.execute(sa.update(t).where(t.c.id == ex_id).values(**values))
        ids[code] = ex_id

        conn.execute(sa.delete(exercise_muscles_t).where(exercise_muscles_t.c.exercise_id == ex_id))
        primary = [m for m in ex.get("primary_muscles", []) if m in muscles]
        if primary:
            conn.execute(
                sa.insert(exercise_muscles_t),
                [{"exercise_id": ex_id, "muscle_group_id": muscles[m][0], "sort_order": i} for i, m in enumerate(primary)],
            )

        conn.execute(
            sa.delete(video_links_t).where(video_links_t.c.exercise_id == ex_id, video_links_t.c.source == "seed")
        )
        if ex.get("video_query"):
            url = video_search_url(ex["video_query"])
            exists = conn.execute(
                sa.select(sa.func.count()).select_from(video_links_t).where(
                    video_links_t.c.exercise_id == ex_id, video_links_t.c.url == url
                )
            ).scalar_one()
            if not exists:
                conn.execute(
                    sa.insert(video_links_t).values(
                        exercise_id=ex_id,
                        provider="youtube",
                        url=url,
                        title=f"{ex['name']}: form demos on YouTube",
                        sort_order=0,
                        source="seed",
                        created_at=now,
                        updated_at=now,
                    )
                )
    return ids


def _seed_programs(conn: Connection, now: datetime, ids: dict[str, int]) -> int:
    t = plans_t
    count = 0
    for prog in load_programs():
        days = [{"title": d["title"], "notes": d.get("notes")} for d in prog["days"]]
        values = {
            "name": prog["name"],
            "description": prog.get("description"),
            "venue_type": prog.get("venue_type", "mixed"),
            "days_json": json.dumps(days),
            "updated_at": now,
        }
        plan_id = conn.execute(
            sa.select(t.c.id).where(t.c.coach_id.is_(None), t.c.catalog_code == prog["code"])
        ).scalar()
        if plan_id is None:
            plan_id = conn.execute(
                sa.insert(t)
                .values(coach_id=None, catalog_code=prog["code"], created_at=now, **values)
                .returning(t.c.id)
            ).scalar_one()
        else:
            conn.execute(sa.update(t).where(t.c.id == plan_id).values(**values))
            conn.execute(sa.delete(plan_items_t).where(plan_items_t.c.training_plan_id == plan_id))
        rows = []
        for day_index, day in enumerate(prog["days"]):
            for item in day["items"]:
                rows.append(
                    {
                        "training_plan_id": plan_id,
                        "exercise_id": ids[item["code"]],
                        "sort_order": len(rows),
                        "day_index": day_index,
                        "sets": item.get("sets"),
                        "reps": item.get("reps"),
                        "duration_sec": item.get("duration_sec"),
                        "rest_sec": item.get("rest_sec"),
                        "notes": item.get("notes"),
                        "row_type": "legacy_line",
                        "created_at": now,
                        "updated_at": now,
                    }
                )
        conn.execute(sa.insert(plan_items_t), rows)
        count += 1
    return count


def _retire_legacy_plan(conn: Connection) -> None:
    """Drop the old one-day starter. Coaches' copies are separate rows and stay."""
    t = plans_t
    for (plan_id,) in conn.execute(
        sa.select(t.c.id).where(t.c.coach_id.is_(None), t.c.catalog_code.is_(None), t.c.name == LEGACY_PLAN_NAME)
    ).all():
        conn.execute(sa.delete(plan_items_t).where(plan_items_t.c.training_plan_id == plan_id))
        conn.execute(sa.delete(t).where(t.c.id == plan_id))


nutrition_t = sa.table(
    "nutrition_templates",
    sa.column("id"),
    sa.column("coach_id"),
    sa.column("name"),
    sa.column("description"),
    sa.column("notes_plan"),
    sa.column("meals_json"),
    sa.column("targets_json"),
    sa.column("catalog_code"),
    sa.column("created_at"),
    sa.column("updated_at"),
)


def load_nutrition_templates() -> list[dict]:
    return json.loads((DATA_DIR / "nutrition_templates.json").read_text(encoding="utf-8"))


def seed_nutrition(conn: Connection) -> int:
    """Upsert platform nutrition templates by catalog_code; adopts the first three by their old names."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    t = nutrition_t
    count = 0
    for tpl in load_nutrition_templates():
        meals = [{**m, "sort_order": i} for i, m in enumerate(tpl["meals"])]
        values = {
            "name": tpl["name"],
            "description": tpl.get("description"),
            "notes_plan": tpl.get("notes_plan"),
            "meals_json": json.dumps(meals),
            "targets_json": json.dumps(tpl["targets"]) if tpl.get("targets") else None,
            "catalog_code": tpl["code"],
            "updated_at": now,
        }
        row_id = conn.execute(
            sa.select(t.c.id).where(t.c.coach_id.is_(None), t.c.catalog_code == tpl["code"])
        ).scalar()
        if row_id is None and tpl.get("legacy_name"):
            row_id = conn.execute(
                sa.select(t.c.id)
                .where(t.c.coach_id.is_(None), t.c.catalog_code.is_(None), t.c.name == tpl["legacy_name"])
                .limit(1)
            ).scalar()
        if row_id is None:
            conn.execute(sa.insert(t).values(coach_id=None, created_at=now, **values))
        else:
            conn.execute(sa.update(t).where(t.c.id == row_id).values(**values))
        count += 1
    return count
