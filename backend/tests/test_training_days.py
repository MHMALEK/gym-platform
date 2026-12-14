"""Multi-day programs: days on plans, assignment to clients, and re-syncing edits."""

from tests.conftest import create_portal_client


async def _exercise_ids(http, coach, n: int) -> list[int]:
    ids = []
    for i in range(n):
        r = await http.post("/exercises", headers=coach.headers, json={"name": f"Move {i}"})
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    return ids


def _line(ex_id: int, day: int, order: int, **extra) -> dict:
    return {"exercise_id": ex_id, "day_index": day, "sort_order": order, "sets": 3, "reps": 10, **extra}


async def _three_day_plan(http, coach) -> tuple[int, list[int]]:
    ex = await _exercise_ids(http, coach, 4)
    r = await http.post(
        "/training-plans",
        headers=coach.headers,
        json={
            "name": "PPL",
            "days": [{"title": "Push"}, {"title": "Pull", "notes": "Grip hard"}, {"title": "Legs"}],
        },
    )
    assert r.status_code == 201, r.text
    plan_id = r.json()["id"]
    items = [
        _line(ex[0], 0, 0, block_id="b1", block_type="superset"),
        _line(ex[1], 0, 1, block_id="b1", block_type="superset"),
        _line(ex[2], 1, 0, notes="Slow eccentric"),
        _line(ex[3], 2, 0),
    ]
    r = await http.put(f"/training-plans/{plan_id}/items", headers=coach.headers, json=items)
    assert r.status_code == 200, r.text
    return plan_id, ex


async def test_plan_keeps_days_and_item_days(http, coach):
    plan_id, _ = await _three_day_plan(http, coach)
    plan = (await http.get(f"/training-plans/{plan_id}", headers=coach.headers)).json()
    assert [d["title"] for d in plan["days"]] == ["Push", "Pull", "Legs"]
    assert plan["days"][1]["notes"] == "Grip hard"
    assert [i["day_index"] for i in plan["items"]] == [0, 0, 1, 2]
    assert plan["items"][0]["block_id"] == plan["items"][1]["block_id"] == "b1"

    r = await http.patch(f"/training-plans/{plan_id}", headers=coach.headers, json={"days": [{"title": "A"}, {"title": "B"}, {"title": "C"}]})
    assert r.status_code == 200
    assert [d["title"] for d in r.json()["days"]] == ["A", "B", "C"]


async def test_plan_without_days_reads_as_one_day(http, coach):
    (ex,) = await _exercise_ids(http, coach, 1)
    plan_id = (await http.post("/training-plans", headers=coach.headers, json={"name": "Old"})).json()["id"]
    await http.put(f"/training-plans/{plan_id}/items", headers=coach.headers, json=[{"exercise_id": ex, "sort_order": 0}])
    plan = (await http.get(f"/training-plans/{plan_id}", headers=coach.headers)).json()
    assert [d["title"] for d in plan["days"]] == [""]
    assert plan["items"][0]["day_index"] == 0


async def test_assigned_client_sees_every_day(http, coach):
    plan_id, _ = await _three_day_plan(http, coach)
    client = await create_portal_client(http, coach)
    r = await http.post(f"/training-plans/{plan_id}/assign", headers=coach.headers, json={"client_ids": [client.id]})
    assert r.status_code == 200, r.text

    plan = (await http.get("/client/me", headers=client.headers)).json()["coaching_plan"]
    assert plan["assigned_training_plan_id"] == plan_id
    assert [d["title"] for d in plan["workout_days"]] == ["Push", "Pull", "Legs"]
    assert [i["day_index"] for i in plan["workout_items"]] == [0, 0, 1, 2]
    assert plan["workout_items"][2]["notes"] == "Slow eccentric"


async def test_sync_updates_untouched_clients_and_skips_edited_ones(http, coach):
    plan_id, ex = await _three_day_plan(http, coach)
    a = await create_portal_client(http, coach, name="Untouched")
    b = await create_portal_client(http, coach, name="Tweaked")
    await http.post(f"/training-plans/{plan_id}/assign", headers=coach.headers, json={"client_ids": [a.id, b.id]})

    # Per-client tweak for b.
    current = (await http.get(f"/clients/{b.id}/coaching-plans", headers=coach.headers)).json()
    tweaked = [{k: v for k, v in it.items() if k not in ("exercise", "exercise_name", "block_sequence")} for it in current["workout_items"]]
    tweaked[2]["reps"] = 5
    r = await http.put(f"/clients/{b.id}/coaching-plans", headers=coach.headers, json={"workout_items": tweaked})
    assert r.status_code == 200, r.text

    assignments = (await http.get(f"/training-plans/{plan_id}/assignments", headers=coach.headers)).json()
    assert {x["client_name"]: x["edited"] for x in assignments} == {"Tweaked": True, "Untouched": False}

    # Coach adds a fourth day to the plan.
    plan = (await http.get(f"/training-plans/{plan_id}", headers=coach.headers)).json()
    items = [{k: it[k] for k in ("exercise_id", "day_index", "sort_order", "sets", "reps", "notes", "block_id", "block_type")} for it in plan["items"]]
    items.append(_line(ex[0], 3, 0))
    await http.put(f"/training-plans/{plan_id}/items", headers=coach.headers, json=items)
    await http.patch(f"/training-plans/{plan_id}", headers=coach.headers, json={"days": [*plan["days"], {"title": "Conditioning"}]})

    r = await http.post(f"/training-plans/{plan_id}/sync", headers=coach.headers, json={})
    assert r.json() == {"updated": [a.id], "skipped_edited": [b.id]}
    seen_a = (await http.get("/client/me", headers=a.headers)).json()["coaching_plan"]
    assert seen_a["workout_days"][-1]["title"] == "Conditioning"
    seen_b = (await http.get("/client/me", headers=b.headers)).json()["coaching_plan"]
    assert len(seen_b["workout_days"]) == 3

    r = await http.post(f"/training-plans/{plan_id}/sync", headers=coach.headers, json={"include_edited": True})
    assert sorted(r.json()["updated"]) == sorted([a.id, b.id])
    seen_b = (await http.get("/client/me", headers=b.headers)).json()["coaching_plan"]
    assert len(seen_b["workout_days"]) == 4
    assignments = (await http.get(f"/training-plans/{plan_id}/assignments", headers=coach.headers)).json()
    assert not any(x["edited"] for x in assignments)


async def test_cannot_assign_or_sync_across_tenants(http, coach, other_coach):
    plan_id, _ = await _three_day_plan(http, coach)
    stranger = await create_portal_client(http, other_coach)
    r = await http.post(f"/training-plans/{plan_id}/assign", headers=coach.headers, json={"client_ids": [stranger.id]})
    assert r.status_code == 404
    r = await http.post(f"/training-plans/{plan_id}/sync", headers=other_coach.headers, json={})
    assert r.status_code == 404
    r = await http.get(f"/training-plans/{plan_id}/assignments", headers=other_coach.headers)
    assert r.status_code == 404


async def test_plan_applied_from_client_page_counts_as_in_sync(http, coach):
    plan_id, _ = await _three_day_plan(http, coach)
    client = await create_portal_client(http, coach)
    plan = (await http.get(f"/training-plans/{plan_id}", headers=coach.headers)).json()
    items = [{k: it[k] for k in ("exercise_id", "day_index", "sort_order", "sets", "reps", "notes", "block_id", "block_type")} for it in plan["items"]]
    r = await http.put(
        f"/clients/{client.id}/coaching-plans",
        headers=coach.headers,
        json={"workout_items": items, "workout_days": plan["days"], "assigned_training_plan_id": plan_id, "program_venue": plan["venue_type"]},
    )
    assert r.status_code == 200, r.text
    assignments = (await http.get(f"/training-plans/{plan_id}/assignments", headers=coach.headers)).json()
    assert assignments == [{"client_id": client.id, "client_name": "Test Client", "edited": False}]
