"""Daily renewal run: missed days still bill once, runs are idempotent, auto-renew can be turned off."""

from datetime import date, datetime, timedelta

import pytest

from app.core.config import settings
from tests.conftest import create_portal_client

CRON = "cron-test-secret"


@pytest.fixture(autouse=True)
def _cron_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "cron_secret", CRON)
    monkeypatch.setattr(settings, "billing_cron_secret", "")


async def _subscription(http, coach, *, ends_on: date, days: int = 30, auto_renew: bool | None = None):
    client = await create_portal_client(http, coach)
    pt = await http.post("/plan-templates", headers=coach.headers,
                         json={"name": "Monthly", "duration_days": days, "price": "100", "currency": "EUR"})
    assert pt.status_code == 201, pt.text
    body = {
        "plan_template_id": pt.json()["id"],
        "starts_at": datetime.combine(ends_on - timedelta(days=days - 1), datetime.min.time()).isoformat(),
        "ends_at": datetime.combine(ends_on, datetime.min.time()).isoformat(),
    }
    if auto_renew is not None:
        body["auto_renew"] = auto_renew
    r = await http.post(f"/clients/{client.id}/subscriptions", headers=coach.headers, json=body)
    assert r.status_code == 201, r.text
    return client, r.json()


async def _run(http):
    r = await http.get("/billing/run-renewals", headers={"Authorization": f"Bearer {CRON}"})
    assert r.status_code == 200, r.text
    return r.json()


async def _renewals(http, coach, client_id, sub_id):
    r = await http.get("/invoices", headers=coach.headers, params={"client_id": client_id, "limit": 100})
    assert r.status_code == 200, r.text
    items = r.json()["items"] if isinstance(r.json(), dict) else r.json()
    return [i for i in items if i.get("subscription_id") == sub_id]


async def _sub(http, coach, client_id):
    return (await http.get(f"/clients/{client_id}/subscriptions", headers=coach.headers)).json()[0]


async def test_missed_day_bills_once_and_extends(http, coach):
    yesterday = date.today() - timedelta(days=1)
    client, sub = await _subscription(http, coach, ends_on=yesterday)

    await _run(http)
    invs = await _renewals(http, coach, client.id, sub["id"])
    assert len(invs) == 1
    assert invs[0]["invoice_period_start"] == str(date.today())
    assert invs[0]["invoice_period_end"] == str(date.today() + timedelta(days=29))
    assert invs[0]["currency"] == "EUR" and invs[0]["status"] == "pending"
    assert (await _sub(http, coach, client.id))["ends_at"].startswith(str(date.today() + timedelta(days=29)))

    await _run(http)  # same day again: nothing new
    assert len(await _renewals(http, coach, client.id, sub["id"])) == 1


async def test_long_gap_catches_up_period_by_period(http, coach):
    client, sub = await _subscription(http, coach, ends_on=date.today() - timedelta(days=20), days=7)
    await _run(http)
    invs = await _renewals(http, coach, client.id, sub["id"])
    # Ended 20 days ago with 7-day terms: periods starting -19, -12, -5 are billed; the next ends in the future.
    assert len(invs) == 3
    assert (await _sub(http, coach, client.id))["ends_at"][:10] > str(date.today())


async def test_not_due_and_auto_renew_off_are_left_alone(http, coach):
    c1, s1 = await _subscription(http, coach, ends_on=date.today() + timedelta(days=3))
    c2, s2 = await _subscription(http, coach, ends_on=date.today() - timedelta(days=1), auto_renew=False)
    await _run(http)
    assert await _renewals(http, coach, c1.id, s1["id"]) == []
    assert await _renewals(http, coach, c2.id, s2["id"]) == []
    assert s2["auto_renew"] is False

    r = await http.patch(f"/clients/{c2.id}/subscriptions/{s2['id']}", headers=coach.headers, json={"auto_renew": True})
    assert r.status_code == 200 and r.json()["auto_renew"] is True
    await _run(http)
    assert len(await _renewals(http, coach, c2.id, s2["id"])) == 1


async def test_auth(http):
    assert (await http.get("/billing/run-renewals")).status_code == 403
    assert (await http.get("/billing/run-renewals", headers={"Authorization": "Bearer nope"})).status_code == 403
    assert (await http.post("/billing/run-renewals", headers={"Authorization": f"Bearer {CRON}"})).status_code == 200
