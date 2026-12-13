"""Happy-path smoke test across the main coach → client flow."""

from datetime import date, timedelta


async def test_coach_to_client_flow(http, coach, portal_client):
    # Coach sees the new client and sends a message.
    r = await http.get(f"/clients/{portal_client.id}", headers=coach.headers)
    assert r.status_code == 200, r.text
    r = await http.post(f"/clients/{portal_client.id}/messages", headers=coach.headers, json={"body": "Welcome!"})
    assert r.status_code == 201, r.text

    # Coach bills the client.
    due = (date.today() + timedelta(days=7)).isoformat()
    r = await http.post(
        "/invoices",
        headers=coach.headers,
        json={"client_id": portal_client.id, "amount": "99.00", "currency": "USD", "due_date": due},
    )
    assert r.status_code == 201, r.text
    invoice_id = r.json()["id"]

    # Client sees profile, message, invoice and PDF, and can reply.
    me = await http.get("/client/me", headers=portal_client.headers)
    assert me.status_code == 200, me.text
    msgs = await http.get("/client/messages", headers=portal_client.headers)
    assert msgs.status_code == 200
    assert any(m["body"] == "Welcome!" for m in msgs.json()["items"])
    r = await http.post("/client/messages", headers=portal_client.headers, json={"body": "Thanks coach"})
    assert r.status_code == 201, r.text
    inv = await http.get(f"/client/invoices/{invoice_id}", headers=portal_client.headers)
    assert inv.status_code == 200
    pdf = await http.get(f"/client/invoices/{invoice_id}/pdf", headers=portal_client.headers)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")

    # Coach marks it paid; client sees the new status.
    r = await http.patch(f"/invoices/{invoice_id}", headers=coach.headers, json={"status": "paid"})
    assert r.status_code == 200, r.text
    assert r.json()["paid_at"] is not None
    inv = await http.get(f"/client/invoices/{invoice_id}", headers=portal_client.headers)
    assert inv.json()["status"] == "paid"

    # Client logs a workout and sees it in history.
    for path in ("/client/reminders", "/client/promotions", "/client/training/log-template"):
        assert (await http.get(path, headers=portal_client.headers)).status_code == 200, path
    r = await http.post(
        "/client/training/sessions",
        headers=portal_client.headers,
        json={"started_at": "2026-12-01T10:00:00", "notes": "Felt strong", "entries": []},
    )
    assert r.status_code == 201, r.text
    session_id = r.json()["id"]
    r = await http.get("/client/training/sessions", headers=portal_client.headers)
    assert session_id in {s["id"] for s in r.json()["items"]}
