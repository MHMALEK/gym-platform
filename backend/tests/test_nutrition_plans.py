"""Nutrition targets, portions, meal times and day variants."""

import json

import sqlalchemy as sa

from app.core.database import engine
from app.schemas.client import DietMeal
from app.services.catalog_seed import load_nutrition_templates, seed_nutrition
from app.services.diet_meals_json import parse_diet_meals_raw
from tests.conftest import create_portal_client

PLAN = {
    "name": "Cut",
    "notes_plan": "Eat slowly.",
    "targets": {"calories": 1800, "protein_g": 150, "carbs_g": 180, "fat_g": 55, "water_ml": 3000},
    "meals": [
        {"name": "Breakfast", "time": "7:30", "variant": "Training day",
         "foods": [{"description": "Oats", "quantity": 60, "unit": "G", "calories": 228, "protein_g": 8}]},
        {"name": "Dinner", "time": "19:00", "variant": " Rest day ", "foods": [{"description": "Cod", "quantity": 180, "unit": "g"}]},
    ],
}


def test_old_meal_json_still_parses():
    old = json.dumps([{"sort_order": 0, "name": "Lunch", "notes": None, "foods": [{"description": "Rice", "calories": 200}]}])
    [meal] = parse_diet_meals_raw(old)
    assert meal.name == "Lunch" and meal.time is None and meal.variant is None and meal.foods[0].quantity is None


def test_meal_time_is_validated():
    assert DietMeal(name="x", time="7:05").time == "07:05"
    for bad in ("25:00", "7pm", "12:60"):
        try:
            DietMeal(name="x", time=bad)
        except ValueError:
            continue
        raise AssertionError(bad)


async def test_template_round_trip_to_client(http, coach):
    r = await http.post("/nutrition-templates", headers=coach.headers, json=PLAN)
    assert r.status_code == 201, r.text
    tpl = r.json()
    assert tpl["targets"]["water_ml"] == 3000
    assert tpl["meals"][0]["time"] == "07:30" and tpl["meals"][0]["foods"][0]["unit"] == "g"
    assert tpl["meals"][1]["variant"] == "Rest day"

    r = await http.patch(f"/nutrition-templates/{tpl['id']}", headers=coach.headers, json={"targets": {"calories": 1900}})
    assert r.json()["targets"] == {"calories": 1900, "protein_g": None, "carbs_g": None, "fat_g": None, "water_ml": None}
    r = await http.patch(f"/nutrition-templates/{tpl['id']}", headers=coach.headers, json={"targets": {}})
    assert r.json()["targets"] is None

    client = await create_portal_client(http, coach)
    r = await http.put(
        f"/clients/{client.id}/coaching-plans",
        headers=coach.headers,
        json={"diet_plan": tpl["notes_plan"], "diet_meals": tpl["meals"], "diet_targets": PLAN["targets"],
              "assigned_nutrition_template_id": tpl["id"]},
    )
    assert r.status_code == 200, r.text
    plan = (await http.get("/client/me", headers=client.headers)).json()["coaching_plan"]
    assert plan["diet_targets"]["protein_g"] == 150
    assert [m["variant"] for m in plan["diet_meals"]] == ["Training day", "Rest day"]
    assert plan["diet_meals"][0]["foods"][0]["quantity"] == 60
    assert plan["diet_plan"] == "Eat slowly."
    assert plan["diet_template_notes"] == "Eat slowly."


async def test_platform_templates_seeded_and_idempotent(http, coach):
    expected = {t["code"] for t in load_nutrition_templates()}
    async with engine.begin() as conn:
        await conn.run_sync(seed_nutrition)
        rows = (await conn.execute(sa.text(
            "select catalog_code, targets_json from nutrition_templates where coach_id is null"
        ))).all()
    assert {r[0] for r in rows} == expected and len(rows) == len(expected)
    assert all(json.loads(r[1])["calories"] > 0 for r in rows)
    catalog = (await http.get("/directory/nutrition-templates", headers=coach.headers)).json()["items"]
    gain = next(t for t in catalog if t["name"].startswith("Muscle gain"))
    copy = (await http.post(f"/nutrition-templates/from-catalog/{gain['id']}", headers=coach.headers)).json()
    assert copy["targets"]["calories"] > 2000
    assert {m["variant"] for m in copy["meals"]} == {"Training day", "Rest day"}
