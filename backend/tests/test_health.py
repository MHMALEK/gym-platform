async def test_health(http):
    r = await http.get("http://testserver/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


async def test_migrations_seed_catalog(http, coach):
    r = await http.get("/directory/exercises", headers=coach.headers)
    assert r.status_code == 200, r.text
    assert r.json()["total"] > 0
