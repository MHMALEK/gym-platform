"""One coach must never see or change another coach's data, and clients only see their own."""

import pytest

from tests.conftest import create_portal_client


@pytest.fixture
async def foreign_client_id(http, other_coach):
    r = await http.post("/clients", headers=other_coach.headers, json={"name": "Not yours"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture
async def foreign_invoice_id(http, other_coach, foreign_client_id):
    r = await http.post(
        "/invoices",
        headers=other_coach.headers,
        json={"client_id": foreign_client_id, "amount": "50.00", "currency": "EUR"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_coach_cannot_read_or_change_foreign_client(http, coach, foreign_client_id):
    h = coach.headers
    assert (await http.get(f"/clients/{foreign_client_id}", headers=h)).status_code == 404
    assert (await http.patch(f"/clients/{foreign_client_id}", headers=h, json={"name": "x"})).status_code == 404
    assert (await http.delete(f"/clients/{foreign_client_id}", headers=h)).status_code == 404
    assert (await http.get(f"/clients/{foreign_client_id}/coaching-plans", headers=h)).status_code == 404
    assert (await http.get(f"/clients/{foreign_client_id}/subscriptions", headers=h)).status_code == 404
    assert (await http.get(f"/clients/{foreign_client_id}/messages", headers=h)).status_code == 404
    r = await http.post(f"/clients/{foreign_client_id}/messages", headers=h, json={"body": "hi"})
    assert r.status_code == 404


async def test_coach_client_list_excludes_foreign_clients(http, coach, foreign_client_id):
    r = await http.get("/clients", headers=coach.headers, params={"limit": 200})
    assert foreign_client_id not in {c["id"] for c in r.json()["items"]}


async def test_coach_cannot_invoice_foreign_client(http, coach, foreign_client_id):
    r = await http.post("/invoices", headers=coach.headers, json={"client_id": foreign_client_id, "amount": "10"})
    assert r.status_code == 404


async def test_coach_cannot_read_or_change_foreign_invoice(http, coach, foreign_invoice_id):
    h = coach.headers
    assert (await http.get(f"/invoices/{foreign_invoice_id}", headers=h)).status_code == 404
    assert (await http.get(f"/invoices/{foreign_invoice_id}/pdf", headers=h)).status_code == 404
    r = await http.patch(f"/invoices/{foreign_invoice_id}", headers=h, json={"status": "paid"})
    assert r.status_code == 404
    assert (await http.delete(f"/invoices/{foreign_invoice_id}", headers=h)).status_code == 404
    r = await http.get("/invoices", headers=h, params={"limit": 200})
    assert foreign_invoice_id not in {i["id"] for i in r.json()["items"]}


async def test_client_sees_only_own_invoices(http, coach):
    alice = await create_portal_client(http, coach, name="Alice")
    bob = await create_portal_client(http, coach, name="Bob")
    r = await http.post("/invoices", headers=coach.headers, json={"client_id": bob.id, "amount": "20"})
    bobs_invoice = r.json()["id"]

    r = await http.get("/client/invoices", headers=alice.headers)
    assert bobs_invoice not in {i["id"] for i in r.json()["items"]}
    assert (await http.get(f"/client/invoices/{bobs_invoice}", headers=alice.headers)).status_code == 404
    assert (await http.get(f"/client/invoices/{bobs_invoice}/pdf", headers=alice.headers)).status_code == 404

    r = await http.get(f"/client/invoices/{bobs_invoice}", headers=bob.headers)
    assert r.status_code == 200
