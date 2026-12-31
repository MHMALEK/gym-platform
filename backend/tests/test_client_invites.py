"""Personal invite links: a client added by the coach first gets their own record, whatever email they use."""

import asyncio
from datetime import datetime, timedelta

from sqlalchemy import select, update

from app.core.database import AsyncSessionLocal
from app.models.client import Client
from app.models.client_device_token import ClientDeviceToken
from tests.conftest import bearer, create_portal_client, make_token


async def add_client(http, coach, **fields) -> int:
    r = await http.post("/clients", headers=coach.headers, json={"name": "Sara", **fields})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def invite(http, coach, client_id, **body) -> str:
    r = await http.post(f"/clients/{client_id}/invite", headers=coach.headers, json=body)
    assert r.status_code == 200, r.text
    return r.json()["invite_code"]


async def sign_up(http, code, token=None):
    return await http.post(
        "/auth/client/bootstrap", headers=bearer(token or make_token()), json={"invite_code": code, "name": "Someone"}
    )


async def access(http, coach, client_id) -> dict:
    return (await http.get(f"/clients/{client_id}/portal-access", headers=coach.headers)).json()


async def test_link_opens_the_prepared_record_with_any_email(http, coach):
    client_id = await add_client(http, coach, email="typed-by-coach@example.test")
    r = await http.put(
        f"/clients/{client_id}/coaching-plans", headers=coach.headers, json={"workout_plan": "Squat 5x5"}
    )
    assert r.status_code == 200, r.text
    code = await invite(http, coach, client_id)

    token = make_token(email="Other.Address@gmail.test")
    r = await sign_up(http, code, token)
    assert r.status_code == 200, r.text
    assert (r.json()["id"], r.json()["created"], r.json()["name"]) == (client_id, False, "Sara")

    me = (await http.get("/client/me", headers=bearer(token))).json()
    assert me["coaching_plan"]["workout_plan"] == "Squat 5x5"
    assert await access(http, coach, client_id) == {
        "connected": True,
        "account_email": "other.address@gmail.test",
        "invite_code": None,
        "invite_expires_at": None,
    }
    # The coach's contact address is theirs to change.
    r = await http.get(f"/clients/{client_id}", headers=coach.headers)
    assert "typed-by-coach@example.test" in r.text


async def test_link_works_once(http, coach):
    client_id = await add_client(http, coach)
    code = await invite(http, coach, client_id)
    owner = make_token()
    assert (await sign_up(http, code, owner)).status_code == 200
    assert (await sign_up(http, code)).status_code == 404
    assert (await http.get(f"/auth/coach-preview/{code}")).status_code == 404
    # The owner signing in again still carries the used code in their sign-up metadata.
    assert (await sign_up(http, code, owner)).json()["id"] == client_id


async def test_two_people_at_once_only_one_gets_in(http, coach):
    client_id = await add_client(http, coach)
    code = await invite(http, coach, client_id)
    results = await asyncio.gather(*(sign_up(http, code) for _ in range(4)))
    assert sorted(r.status_code for r in results) == [200, 404, 404, 404]


async def test_expired_link_is_refused_and_replaced(http, coach):
    client_id = await add_client(http, coach)
    code = await invite(http, coach, client_id)
    async with AsyncSessionLocal() as db:
        past = datetime.utcnow() - timedelta(minutes=1)
        await db.execute(update(Client).where(Client.id == client_id).values(invite_expires_at=past))
        await db.commit()
    assert (await sign_up(http, code)).status_code == 404
    assert (await http.get(f"/auth/coach-preview/{code}")).status_code == 404
    assert (await access(http, coach, client_id))["invite_code"] is None
    assert await invite(http, coach, client_id) != code


async def test_same_link_until_renewed(http, coach):
    client_id = await add_client(http, coach)
    code = await invite(http, coach, client_id)
    assert await invite(http, coach, client_id) == code
    new = await invite(http, coach, client_id, renew=True)
    assert new != code
    assert (await sign_up(http, code)).status_code == 404
    assert (await sign_up(http, new)).status_code == 200


async def test_preview_names_the_client_only_for_a_personal_link(http, coach):
    code = await invite(http, coach, await add_client(http, coach))
    r = await http.get(f"/auth/coach-preview/{code.upper()}")
    assert (r.json()["client_name"], r.json()["invite_code"]) == ("Sara", code)
    r = await http.get(f"/auth/coach-preview/{coach.invite_code}")
    assert r.json()["client_name"] is None


async def test_account_with_another_profile_is_told_and_can_be_moved(http, coach):
    """Repairs a client who already signed up into an empty duplicate."""
    duplicate = await create_portal_client(http, coach)
    client_id = await add_client(http, coach)
    code = await invite(http, coach, client_id)

    r = await sign_up(http, code, duplicate.token)
    assert r.status_code == 409
    assert (await access(http, coach, client_id))["invite_code"] == code  # not used up

    r = await http.delete(f"/clients/{duplicate.id}/account", headers=coach.headers)
    assert r.status_code == 200 and r.json()["connected"] is False
    assert (await sign_up(http, code, duplicate.token)).json()["id"] == client_id


async def test_disconnect_locks_the_wrong_person_out(http, coach):
    client_id = await add_client(http, coach)
    code = await invite(http, coach, client_id)
    wrong = make_token()
    await sign_up(http, code, wrong)
    async with AsyncSessionLocal() as db:
        db.add(ClientDeviceToken(client_id=client_id, token=f"ExponentPushToken[{code}]"))
        await db.commit()

    assert (await http.delete(f"/clients/{client_id}/account", headers=coach.headers)).status_code == 200
    assert (await http.get("/client/me", headers=bearer(wrong))).status_code == 403
    assert (await sign_up(http, code, wrong)).status_code == 404
    async with AsyncSessionLocal() as db:
        left = await db.execute(select(ClientDeviceToken).where(ClientDeviceToken.client_id == client_id))
        assert left.first() is None  # no more notifications to their phone

    right = await sign_up(http, await invite(http, coach, client_id))
    assert right.json()["id"] == client_id


async def test_connected_client_gets_no_new_link(http, coach, portal_client):
    r = await http.post(f"/clients/{portal_client.id}/invite", headers=coach.headers, json={})
    assert r.status_code == 409


async def test_coach_account_cannot_use_the_link(http, coach, other_coach):
    code = await invite(http, coach, await add_client(http, coach))
    assert (await sign_up(http, code, other_coach.token)).status_code == 403


async def test_email_match_with_the_general_code_closes_the_personal_link(http, coach):
    token = make_token(email="match@example.test")
    client_id = await add_client(http, coach, email="match@example.test")
    code = await invite(http, coach, client_id)
    assert (await sign_up(http, coach.invite_code, token)).json()["id"] == client_id
    assert (await sign_up(http, code)).status_code == 404


async def test_other_coaches_and_clients_cannot_touch_access(http, coach, other_coach, portal_client):
    client_id = await add_client(http, coach)
    for headers, expected in ((other_coach.headers, 404), (portal_client.headers, 403)):
        assert (await http.get(f"/clients/{client_id}/portal-access", headers=headers)).status_code == expected
        assert (await http.post(f"/clients/{client_id}/invite", headers=headers, json={})).status_code == expected
        assert (await http.delete(f"/clients/{client_id}/account", headers=headers)).status_code == expected
