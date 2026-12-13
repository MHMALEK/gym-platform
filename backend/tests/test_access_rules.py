"""Coaches are tenants: their clients use the portal only while both are active."""

import pytest
from sqlalchemy import update

from app.core.database import AsyncSessionLocal
from app.models.coach import Coach as CoachRow
from tests.conftest import create_coach, create_portal_client

PORTAL_ROUTES = ["/client/invoices", "/client/messages", "/client/training/sessions", "/client/reminders"]


async def _set_coach_status(coach_id: int, value: str) -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(update(CoachRow).where(CoachRow.id == coach_id).values(account_status=value))
        await db.commit()


async def _set_client_status(http, coach, client_id: int, value: str) -> None:
    r = await http.patch(f"/clients/{client_id}", headers=coach.headers, json={"status": value})
    assert r.status_code == 200, r.text


async def test_invite_signup_lands_active(http, coach):
    client = await create_portal_client(http, coach)
    me = (await http.get("/client/me", headers=client.headers)).json()
    assert me["access"] == "active"
    assert me["coaching_plan"] is not None
    for path in PORTAL_ROUTES:
        assert (await http.get(path, headers=client.headers)).status_code == 200, path


@pytest.mark.parametrize("status_value", ["inactive", "archived"])
async def test_paused_client_is_locked_out_until_reactivated(http, coach, status_value):
    client = await create_portal_client(http, coach)
    await _set_client_status(http, coach, client.id, status_value)

    me = await http.get("/client/me", headers=client.headers)
    assert me.status_code == 200
    assert me.json()["access"] == "client_inactive"
    assert me.json()["coaching_plan"] is None
    for path in PORTAL_ROUTES:
        r = await http.get(path, headers=client.headers)
        assert r.status_code == 403, path
        assert r.json()["detail"]["code"] == "client_inactive"
    r = await http.post("/client/messages", headers=client.headers, json={"body": "hello?"})
    assert r.status_code == 403

    await _set_client_status(http, coach, client.id, "active")
    assert (await http.get("/client/messages", headers=client.headers)).status_code == 200


async def test_suspended_coach_locks_out_coach_and_clients(http):
    coach = await create_coach(http)
    client = await create_portal_client(http, coach)
    await _set_coach_status(coach.id, "suspended")
    try:
        r = await http.get("/clients", headers=coach.headers)
        assert r.status_code == 403
        assert r.json()["detail"]["code"] == "coach_suspended"

        me = await http.get("/client/me", headers=client.headers)
        assert me.json()["access"] == "coach_inactive"
        r = await http.get("/client/invoices", headers=client.headers)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "coach_inactive"
    finally:
        await _set_coach_status(coach.id, "active")
    assert (await http.get("/clients", headers=coach.headers)).status_code == 200
    assert (await http.get("/client/invoices", headers=client.headers)).status_code == 200


async def test_other_coaches_unaffected_by_suspension(http, coach, other_coach):
    await _set_coach_status(other_coach.id, "suspended")
    try:
        assert (await http.get("/clients", headers=coach.headers)).status_code == 200
    finally:
        await _set_coach_status(other_coach.id, "active")
