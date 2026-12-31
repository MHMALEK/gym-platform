"""Push notifications: who is told about what, and that Expo trouble never breaks a request."""

from datetime import date, timedelta

import pytest

from app.core.config import settings
from app.services import push
from tests.conftest import create_portal_client

CRON = "cron-test-secret"


class FakeExpo:
    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.dead: set[str] = set()  # rejected when sending
        self.receipts: dict[str, dict] = {}
        self.down = False

    async def post(self, path: str, payload):
        if self.down:
            raise RuntimeError("Expo push HTTP 503")
        if path == "getReceipts":
            return {i: self.receipts[i] for i in payload["ids"] if i in self.receipts}
        assert len(payload) <= 100
        self.sent += payload
        return [
            {"status": "error", "message": "gone", "details": {"error": "DeviceNotRegistered"}}
            if m["to"] in self.dead
            else {"status": "ok", "id": f"ticket-{m['to']}"}
            for m in payload
        ]

    def take(self) -> list[tuple[str, str, str]]:
        out = [(m["to"], m["title"], m["data"]["url"]) for m in self.sent]
        self.sent = []
        return out


@pytest.fixture
def expo(monkeypatch: pytest.MonkeyPatch) -> FakeExpo:
    fake = FakeExpo()
    monkeypatch.setattr(push, "_post", fake.post)
    monkeypatch.setattr(settings, "cron_secret", CRON)
    return fake


_n = 0


def _token() -> str:
    global _n
    _n += 1
    return f"ExponentPushToken[device-{_n}]"


async def _register(http, who, path: str, token: str | None = None) -> str:
    token = token or _token()
    r = await http.post(f"{path}/device-tokens", headers=who.headers, json={"token": token, "platform": "ios"})
    assert r.status_code == 201, r.text
    return token


async def _daily(http) -> dict:
    r = await http.get("/notifications/run-daily", headers={"Authorization": f"Bearer {CRON}"})
    assert r.status_code == 200, r.text
    return r.json()


async def _invoice(http, coach, client, due: date, **extra) -> dict:
    r = await http.post(
        "/invoices", headers=coach.headers,
        json={"client_id": client.id, "amount": "10", "due_date": due.isoformat(), **extra},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_messages_reach_the_other_side_only(http, coach, portal_client, expo):
    coach_phone = await _register(http, coach, "/me")
    client_phone = await _register(http, portal_client, "/client")
    bystander = await create_portal_client(http, coach)
    await _register(http, bystander, "/client")

    r = await http.post(f"/clients/{portal_client.id}/messages", headers=coach.headers, json={"body": "سلام " * 100})
    assert r.status_code == 201 and r.json()["message"]["body"]
    assert len(expo.sent[0]["body"]) <= push.PREVIEW_LEN
    [(to, _, url)] = expo.take()
    assert (to, url) == (client_phone, "/messages")

    r = await http.post("/client/messages", headers=portal_client.headers, json={"body": "hi"})
    assert r.status_code == 201
    assert expo.take() == [(coach_phone, "Test Client", f"/clients/messages/{portal_client.id}")]


async def test_plan_notifies_when_assigned_not_on_later_saves(http, coach, portal_client, expo):
    phone = await _register(http, portal_client, "/client")
    plan = (await http.post("/training-plans", headers=coach.headers, json={"name": "Secret name", "items": []})).json()
    url = f"/clients/{portal_client.id}/coaching-plans"

    r = await http.post(f"/training-plans/{plan['id']}/assign", headers=coach.headers,
                        json={"client_ids": [portal_client.id]})
    assert r.status_code == 200, r.text
    assert expo.take() == [(phone, "New training plan", "/plans")]

    same = {"assigned_training_plan_id": plan["id"], "workout_plan": "edited"}
    assert (await http.put(url, headers=coach.headers, json=same)).status_code == 200
    assert (await http.put(url, headers=coach.headers, json={"assigned_training_plan_id": None})).status_code == 200
    assert expo.take() == []

    assert (await http.put(url, headers=coach.headers, json=same)).status_code == 200
    assert expo.take() == [(phone, "New training plan", "/plans")]

    food = await http.post("/nutrition-templates", headers=coach.headers, json={"name": "Cut", "meals": []})
    assert food.status_code == 201, food.text
    body = {**same, "assigned_nutrition_template_id": food.json()["id"]}
    assert (await http.put(url, headers=coach.headers, json=body)).status_code == 200
    assert expo.take() == [(phone, "New nutrition plan", "/plans")]


async def test_paused_client_gets_nothing(http, coach, portal_client, expo):
    await _register(http, portal_client, "/client")
    r = await http.patch(f"/clients/{portal_client.id}", headers=coach.headers, json={"status": "inactive"})
    assert r.status_code == 200, r.text
    await http.post(f"/clients/{portal_client.id}/messages", headers=coach.headers, json={"body": "hi"})
    await _invoice(http, coach, portal_client, date.today())
    await _daily(http)
    assert expo.take() == []


async def test_invoice_reminders_once_per_stage(http, coach, portal_client, expo):
    phone = await _register(http, portal_client, "/client")
    today = date.today()
    soon = await _invoice(http, coach, portal_client, today + timedelta(days=2))
    due = await _invoice(http, coach, portal_client, today)
    late = await _invoice(http, coach, portal_client, today - timedelta(days=1))
    await _invoice(http, coach, portal_client, today + timedelta(days=30))
    await _invoice(http, coach, portal_client, today - timedelta(days=60))
    await _invoice(http, coach, portal_client, today, status="paid")
    expected = {(phone, "Invoice reminder", f"/invoices/{i['id']}") for i in (soon, due, late)}

    await _daily(http)
    bodies = {m["data"]["url"]: m["body"] for m in expo.sent}
    assert bodies[f"/invoices/{soon['id']}"].endswith("is due in 2 days.")
    assert bodies[f"/invoices/{due['id']}"].endswith("is due today.")
    sent = expo.take()
    assert len(sent) == 3 and set(sent) == expected
    await _daily(http)
    assert expo.take() == []

    # A new due date starts over.
    r = await http.patch(f"/invoices/{late['id']}", headers=coach.headers, json={"due_date": str(today + timedelta(days=1))})
    assert r.status_code == 200, r.text
    await _daily(http)
    assert expo.take() == [(phone, "Invoice reminder", f"/invoices/{late['id']}")]


async def test_phone_follows_the_last_account_that_signed_in(http, coach, portal_client, expo):
    phone = await _register(http, portal_client, "/client")
    await _register(http, portal_client, "/client", phone)  # same phone again: still one push
    await http.post(f"/clients/{portal_client.id}/messages", headers=coach.headers, json={"body": "one"})
    assert len(expo.take()) == 1

    second = await create_portal_client(http, coach)
    await _register(http, second, "/client", phone)
    await http.post(f"/clients/{portal_client.id}/messages", headers=coach.headers, json={"body": "private"})
    assert expo.take() == []

    # Only the owner can remove it.
    await http.delete(f"/client/device-tokens/{phone}", headers=portal_client.headers)
    await http.post(f"/clients/{second.id}/messages", headers=coach.headers, json={"body": "x"})
    assert len(expo.take()) == 1
    r = await http.delete(f"/client/device-tokens/{phone}", headers=second.headers)
    assert r.status_code == 200
    await http.post(f"/clients/{second.id}/messages", headers=coach.headers, json={"body": "x"})
    assert expo.take() == []


async def test_expo_down_does_not_lose_the_message(http, coach, portal_client, expo):
    await _register(http, portal_client, "/client")
    await _register(http, coach, "/me")
    expo.down = True
    r = await http.post(f"/clients/{portal_client.id}/messages", headers=coach.headers, json={"body": "hi"})
    assert r.status_code == 201
    msgs = (await http.get("/client/messages", headers=portal_client.headers)).json()["items"]
    assert [m["body"] for m in msgs] == ["hi"]
    assert (await http.post("/me/notifications/test", headers=coach.headers)).status_code == 502
    await _daily(http)
    expo.down = False
    assert (await http.post("/me/notifications/test", headers=coach.headers)).status_code == 200


async def test_uninstalled_phones_are_forgotten(http, coach, portal_client, expo):
    rejected = await _register(http, portal_client, "/client")
    uninstalled = await _register(http, portal_client, "/client")
    expo.dead.add(rejected)

    async def message() -> list[str]:
        await http.post(f"/clients/{portal_client.id}/messages", headers=coach.headers, json={"body": "x"})
        return [to for to, _, _ in expo.take()]

    assert set(await message()) == {rejected, uninstalled}
    assert await message() == [uninstalled]
    expo.receipts[f"ticket-{uninstalled}"] = {
        "status": "error", "message": "gone", "details": {"error": "DeviceNotRegistered"},
    }
    assert (await _daily(http))["devices_dropped"] == 1
    assert await message() == []


async def test_register_rejects_junk_and_caps_devices(http, coach, portal_client, expo):
    r = await http.post("/client/device-tokens", headers=portal_client.headers, json={"token": "nope"})
    assert r.status_code == 422
    phones = [await _register(http, portal_client, "/client") for _ in range(push.MAX_DEVICES_PER_ACCOUNT + 2)]
    await http.post(f"/clients/{portal_client.id}/messages", headers=coach.headers, json={"body": "x"})
    assert {to for to, _, _ in expo.take()} == set(phones[2:])


async def test_daily_run_needs_the_cron_secret(http, expo):
    assert (await http.get("/notifications/run-daily")).status_code == 403
