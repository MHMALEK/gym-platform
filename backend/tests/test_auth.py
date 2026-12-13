"""Coach and client authentication with dev bypass off, as in production."""

from tests.conftest import bearer, create_portal_client, make_token


async def test_coach_bootstrap_is_idempotent(http):
    token = make_token()
    first = await http.post("/auth/bootstrap", headers=bearer(token))
    second = await http.post("/auth/bootstrap", headers=bearer(token))
    assert first.status_code == second.status_code == 200
    assert first.json()["created"] is True
    assert second.json()["created"] is False
    assert first.json()["id"] == second.json()["id"]


async def test_whoami_identifies_coach_and_client(http, coach, portal_client):
    r = await http.get("/auth/whoami", headers=coach.headers)
    assert r.json()["id"] == coach.id
    r = await http.get("/auth/whoami", headers=portal_client.headers)
    assert r.json()["id"] == portal_client.id
    assert r.json()["coach_id"] == coach.id


async def test_coach_routes_require_auth(http, coach):
    assert (await http.get("/clients")).status_code == 401
    assert (await http.get("/clients", headers=bearer("not-a-valid-token"))).status_code == 401
    assert (await http.get("/clients", headers={"Authorization": "Basic abc"})).status_code == 401


async def test_client_routes_require_auth(http):
    assert (await http.get("/client/me")).status_code == 401
    assert (await http.get("/client/me", headers=bearer("not-a-valid-token"))).status_code == 401


async def test_authenticated_user_without_profile_is_rejected(http):
    headers = bearer(make_token())
    assert (await http.get("/clients", headers=headers)).status_code == 403
    assert (await http.get("/client/me", headers=headers)).status_code == 403


async def test_coach_preview_by_invite_code(http, coach):
    r = await http.get(f"/auth/coach-preview/{coach.invite_code.upper()}")
    assert r.status_code == 200
    assert r.json()["invite_code"] == coach.invite_code
    assert (await http.get("/auth/coach-preview/nope-nope")).status_code == 404


async def test_client_signup_requires_valid_invite(http, coach):
    token = make_token()
    r = await http.post("/auth/client/bootstrap", headers=bearer(token), json={})
    assert r.status_code == 400
    r = await http.post("/auth/client/bootstrap", headers=bearer(token), json={"invite_code": "wrongcode"})
    assert r.status_code == 404


async def test_client_signup_links_to_coach_and_appears_on_roster(http, coach):
    client = await create_portal_client(http, coach, name="Roster Check")
    assert client.coach_id == coach.id
    r = await http.get("/clients", headers=coach.headers, params={"limit": 200})
    assert client.id in {c["id"] for c in r.json()["items"]}


async def test_client_login_on_new_device_needs_no_invite(http, coach):
    client = await create_portal_client(http, coach)
    r = await http.post("/auth/client/bootstrap", headers=client.headers, json={})
    assert r.status_code == 200, r.text
    assert r.json()["id"] == client.id


async def test_client_cannot_use_coach_routes(http, portal_client):
    r = await http.get("/clients", headers=portal_client.headers)
    assert r.status_code == 403


async def test_coach_cannot_use_client_routes(http, coach):
    r = await http.get("/client/me", headers=coach.headers)
    assert r.status_code == 403


async def test_coach_account_cannot_become_client(http, coach, other_coach):
    r = await http.post(
        "/auth/client/bootstrap", headers=coach.headers, json={"invite_code": other_coach.invite_code}
    )
    assert r.status_code == 403


async def test_client_account_cannot_become_coach(http, portal_client):
    r = await http.post("/auth/bootstrap", headers=portal_client.headers)
    assert r.status_code == 403
