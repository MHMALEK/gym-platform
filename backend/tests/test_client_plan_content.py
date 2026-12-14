"""Everything the coach puts in a plan reaches the client, and rich text is sanitised."""

from tests.conftest import create_portal_client

EXERCISE = {
    "name": "Goblet squat",
    "description": "Hold a dumbbell at the chest.",
    "tips": "Elbows inside knees.",
    "common_mistakes": "Heels lifting.",
    "correct_form_cues": "Chest up.",
    "setup_notes": "Feet shoulder width.",
    "safety_notes": "Stop on knee pain.",
    "instructions": ["Brace", "Sit down", "Stand up"],
    "demo_media_url": "https://cdn.example.com/goblet.gif",
    "thumbnail_url": "https://cdn.example.com/goblet.jpg",
}


async def test_client_sees_every_field_the_coach_added(http, coach):
    ex = (await http.post("/exercises", headers=coach.headers, json=EXERCISE)).json()
    r = await http.post(
        f"/exercises/{ex['id']}/video-links",
        headers=coach.headers,
        json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "title": "Form check"},
    )
    assert r.status_code == 201, r.text
    asset = (
        await http.post(
            "/media/register",
            headers=coach.headers,
            json={"storage_provider": "external", "public_url": "https://cdn.example.com/goblet.mp4", "content_type": "video/mp4"},
        )
    ).json()
    r = await http.post(f"/exercises/{ex['id']}/media", headers=coach.headers, json={"media_asset_id": asset["id"]})
    assert r.status_code == 201, r.text

    plan = (
        await http.post(
            "/training-plans",
            headers=coach.headers,
            json={
                "name": "Legs",
                "workout_rich_html": '<p>Warm up first</p><script>alert(1)</script><a href="javascript:alert(1)">x</a>',
                "days": [{"title": "Lower", "notes": "Go heavy"}],
            },
        )
    ).json()
    assert "<script" not in plan["workout_rich_html"]
    assert "javascript:" not in plan["workout_rich_html"]
    await http.put(
        f"/training-plans/{plan['id']}/items",
        headers=coach.headers,
        json=[{"exercise_id": ex["id"], "sort_order": 0, "sets": 3, "reps": 10, "rest_sec": 90, "notes": "Slow down", "tempo": "3-1-1-0", "rpe": 8, "weight_kg": 20}],
    )
    client = await create_portal_client(http, coach)
    r = await http.post(f"/training-plans/{plan['id']}/assign", headers=coach.headers, json={"client_ids": [client.id]})
    assert r.status_code == 200, r.text

    me = (await http.get("/client/me", headers=client.headers)).json()
    cp = me["coaching_plan"]
    assert cp["workout_rich_html"] == "<p>Warm up first</p><a rel=\"noopener noreferrer\">x</a>"
    assert cp["workout_days"] == [{"title": "Lower", "notes": "Go heavy"}]
    item = cp["workout_items"][0]
    for k, v in {"sets": 3, "reps": 10, "rest_sec": 90, "notes": "Slow down", "tempo": "3-1-1-0", "rpe": 8, "weight_kg": 20}.items():
        assert item[k] == v, k
    exr = item["exercise"]
    for k, v in EXERCISE.items():
        assert exr[k] == v, k
    assert [v["url"] for v in exr["video_links"]] == ["https://www.youtube.com/watch?v=dQw4w9WgXcQ"]
    assert exr["media"] == [{"url": "https://cdn.example.com/goblet.mp4", "content_type": "video/mp4", "role": "gallery"}]


async def test_client_rich_html_is_sanitised_on_save(http, coach):
    client = await create_portal_client(http, coach)
    r = await http.put(
        f"/clients/{client.id}/coaching-plans",
        headers=coach.headers,
        json={"workout_rich_html": '<p onclick="x()">Hi</p><iframe src="https://evil.example"></iframe><iframe src="https://www.youtube.com/embed/abc"></iframe>'},
    )
    assert r.status_code == 200, r.text
    html = (await http.get("/client/me", headers=client.headers)).json()["coaching_plan"]["workout_rich_html"]
    assert html == '<p>Hi</p><iframe src="https://www.youtube.com/embed/abc"></iframe>'


async def test_logged_session_keeps_the_day_title(http, coach):
    client = await create_portal_client(http, coach)
    r = await http.post(
        "/client/training/sessions",
        headers=client.headers,
        json={"title": "Pull day", "entries": [{"exercise_id": None, "exercise_name": "Row", "sort_order": 0, "sets": [], "completed": True}]},
    )
    assert r.status_code in (200, 201), r.text
    items = (await http.get("/client/training/sessions", headers=client.headers)).json()["items"]
    assert items[0]["title"] == "Pull day"
