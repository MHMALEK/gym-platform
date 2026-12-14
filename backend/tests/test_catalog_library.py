"""Platform exercise library and starter programs."""

import sqlalchemy as sa

from app.core.database import engine
from app.services.catalog_seed import load_exercises, load_programs, seed_catalog
from tests.conftest import create_portal_client

MUSCLES = {
    "chest", "upper_back", "lower_back", "lats", "shoulders", "traps", "biceps", "triceps", "forearms", "core",
    "obliques", "glutes", "quads", "hamstrings", "calves", "hip_flexors", "adductors", "full_body", "cardio",
}


def test_library_data_is_complete():
    exercises = load_exercises()
    codes = [e["code"] for e in exercises]
    assert len(codes) == len(set(codes)) >= 140
    for e in exercises:
        assert e["name"] and e["description"] and e["video_query"], e["code"]
        assert len(e["instructions"]) >= 3, e["code"]
        assert e["primary_muscles"] and set(e["primary_muscles"] + e["secondary_muscles"]) <= MUSCLES, e["code"]
        assert e["venue_type"] in ("home", "commercial_gym", "both"), e["code"]
        assert e["difficulty"] in ("beginner", "intermediate", "advanced"), e["code"]
    for p in load_programs():
        assert len(p["days"]) >= 2, p["code"]
        for day in p["days"]:
            for item in day["items"]:
                assert item["code"] in codes, (p["code"], item["code"])


async def _counts():
    async with engine.connect() as conn:
        ex = (await conn.execute(sa.text("select count(*) from exercises where coach_id is null"))).scalar_one()
        plans = (await conn.execute(sa.text("select count(*) from training_plans where coach_id is null"))).scalar_one()
        items = (await conn.execute(sa.text(
            "select count(*) from training_plan_items i join training_plans p on p.id = i.training_plan_id where p.coach_id is null"
        ))).scalar_one()
        links = (await conn.execute(sa.text("select count(*) from exercise_video_links where source = 'seed'"))).scalar_one()
    return ex, plans, items, links


async def test_seed_is_idempotent(http):
    before = await _counts()
    assert before[0] == len(load_exercises())
    assert before[1] == len(load_programs())
    async with engine.begin() as conn:
        await conn.run_sync(seed_catalog)
    assert await _counts() == before


async def test_catalog_is_filterable_and_detailed(http, coach):
    r = await http.get("/directory/exercises", headers=coach.headers, params={"limit": 200})
    assert r.json()["total"] == len(load_exercises())
    groups = (await http.get("/directory/muscle-groups", headers=coach.headers)).json()
    groups = groups.get("items", groups) if isinstance(groups, dict) else groups
    glutes = next(g["id"] for g in groups if g["code"] == "glutes")
    r = await http.get("/directory/exercises", headers=coach.headers, params={"muscle_group_id": glutes, "venue_compat": "home"})
    names = [e["name"] for e in r.json()["items"]]
    assert "Glute bridge" in names and "Barbell hip thrust" not in names
    squat = next(e for e in (await http.get("/directory/exercises", headers=coach.headers, params={"q": "Goblet squat"})).json()["items"] if e["name"] == "Goblet squat")
    assert squat["instructions"] and squat["video_links"][0]["url"].startswith("https://www.youtube.com/results?search_query=")


async def test_starter_program_copies_as_multi_day_plan(http, coach):
    catalog = (await http.get("/directory/training-plans", headers=coach.headers, params={"limit": 50})).json()["items"]
    ppl = next(p for p in catalog if p["name"].startswith("Push / pull / legs"))
    plan = (await http.post(f"/training-plans/from-catalog/{ppl['id']}", headers=coach.headers)).json()
    assert [d["title"] for d in plan["days"]] == ["Push", "Pull", "Legs"]
    assert {it["day_index"] for it in plan["items"]} == {0, 1, 2}
    client = await create_portal_client(http, coach)
    r = await http.post(f"/training-plans/{plan['id']}/assign", headers=coach.headers, json={"client_ids": [client.id]})
    assert r.status_code == 200, r.text
    me = (await http.get("/client/me", headers=client.headers)).json()
    assert len(me["coaching_plan"]["workout_days"]) == 3


async def test_equipment_filter_is_exact(http, coach):
    r = await http.get("/directory/exercises", headers=coach.headers, params={"equipment": "machine", "limit": 200})
    assert r.json()["items"] and {e["equipment"] for e in r.json()["items"]} == {"machine"}
