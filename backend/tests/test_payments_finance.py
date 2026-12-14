"""Manual payments, finance totals by currency, client view of invoices."""

from datetime import date, timedelta

from tests.conftest import create_portal_client


async def _invoice(http, coach, client_id, amount, currency=None, **extra):
    body = {"client_id": client_id, "amount": str(amount), **extra}
    if currency:
        body["currency"] = currency
    r = await http.post("/invoices", headers=coach.headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def test_record_and_revert_payment(http, coach):
    client = await create_portal_client(http, coach)
    await http.patch("/me", headers=coach.headers, json={"payment_instructions": "Bank: Example Bank\nIBAN: TEST"})
    inv = await _invoice(http, coach, client.id, 80, "EUR")

    r = await http.post(f"/invoices/{inv['id']}/record-payment", headers=coach.headers,
                        json={"method": "cash", "paid_on": str(date.today() - timedelta(days=2)), "note": " in gym "})
    assert r.status_code == 200, r.text
    paid = r.json()
    assert paid["status"] == "paid" and paid["payment_method"] == "cash" and paid["payment_note"] == "in gym"
    assert paid["paid_at"].startswith(str(date.today() - timedelta(days=2)))

    seen = (await http.get(f"/client/invoices/{inv['id']}", headers=client.headers)).json()
    assert seen["status"] == "paid" and seen["payment_method"] == "cash" and seen["paid_at"]
    me = (await http.get("/client/me", headers=client.headers)).json()
    assert me["coach_payment_instructions"].startswith("Bank:")
    pdf = await http.get(f"/client/invoices/{inv['id']}/pdf", headers=client.headers)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"

    r = await http.post(f"/invoices/{inv['id']}/revert-payment", headers=coach.headers)
    assert r.json()["status"] == "pending" and r.json()["paid_at"] is None and r.json()["payment_method"] is None
    assert (await http.post(f"/invoices/{inv['id']}/revert-payment", headers=coach.headers)).status_code == 409


async def test_patch_away_from_paid_clears_paid_date(http, coach):
    client = await create_portal_client(http, coach)
    inv = await _invoice(http, coach, client.id, 10)
    r = await http.patch(f"/invoices/{inv['id']}", headers=coach.headers, json={"status": "paid"})
    assert r.json()["paid_at"]
    r = await http.patch(f"/invoices/{inv['id']}", headers=coach.headers, json={"status": "pending"})
    assert r.json()["paid_at"] is None


async def test_future_or_cancelled_payment_rejected(http, coach):
    client = await create_portal_client(http, coach)
    inv = await _invoice(http, coach, client.id, 10)
    r = await http.post(f"/invoices/{inv['id']}/record-payment", headers=coach.headers,
                        json={"method": "cash", "paid_on": str(date.today() + timedelta(days=1))})
    assert r.status_code == 422
    r = await http.post(f"/invoices/{inv['id']}/record-payment", headers=coach.headers, json={"method": "crypto"})
    assert r.status_code == 422
    await http.patch(f"/invoices/{inv['id']}", headers=coach.headers, json={"status": "cancelled"})
    r = await http.post(f"/invoices/{inv['id']}/record-payment", headers=coach.headers, json={"method": "cash"})
    assert r.status_code == 409


async def test_default_currency_used_for_new_invoices_and_plans(http, coach):
    r = await http.patch("/me", headers=coach.headers, json={"default_currency": "irr"})
    assert r.json()["default_currency"] == "IRR"
    assert (await http.patch("/me", headers=coach.headers, json={"default_currency": "euros"})).status_code == 422
    client = await create_portal_client(http, coach)
    assert (await _invoice(http, coach, client.id, 5))["currency"] == "IRR"
    r = await http.post("/plan-templates", headers=coach.headers, json={"name": "Monthly", "duration_days": 30, "price": "100"})
    assert r.json()["currency"] == "IRR"


async def test_finance_totals_keep_currencies_apart(http, coach, other_coach):
    await http.patch("/me", headers=coach.headers, json={"default_currency": "EUR"})
    a = await create_portal_client(http, coach, name="A")
    b = await create_portal_client(http, coach, name="B")
    paid_eur = await _invoice(http, coach, a.id, 100, "EUR")
    await http.post(f"/invoices/{paid_eur['id']}/record-payment", headers=coach.headers, json={"method": "bank_transfer"})
    await _invoice(http, coach, b.id, 40, "EUR", due_date=str(date.today() - timedelta(days=45)))
    await _invoice(http, coach, b.id, 7000000, "IRR", due_date=str(date.today() + timedelta(days=5)))
    cancelled = await _invoice(http, coach, a.id, 999, "EUR")
    await http.patch(f"/invoices/{cancelled['id']}", headers=coach.headers, json={"status": "cancelled"})
    other_client = await create_portal_client(http, other_coach)
    await _invoice(http, other_coach, other_client.id, 5000, "EUR")

    s = (await http.get("/finance/summary", headers=coach.headers)).json()
    totals = {t["currency"]: t for t in s["totals"]}
    assert [t["currency"] for t in s["totals"]] == ["EUR", "IRR"]
    eur, irr = totals["EUR"], totals["IRR"]
    assert float(eur["invoiced"]) == 140 and eur["invoiced_count"] == 2
    assert float(eur["collected"]) == 100 and float(eur["outstanding"]) == 40 and float(eur["overdue"]) == 40
    assert float(irr["outstanding"]) == 7000000 and float(irr["overdue"]) == 0
    aging = {x["currency"]: x for x in s["aging"]}
    assert float(aging["EUR"]["days_31_60"]) == 40 and float(aging["IRR"]["not_due"]) == 7000000
    assert [p["method"] for p in s["payments"]] == ["bank_transfer"]
    month = date.today().strftime("%Y-%m")
    assert any(m["month"] == month and m["currency"] == "EUR" and float(m["collected"]) == 100 for m in s["by_month"])

    dash = (await http.get("/me", headers=coach.headers, params={"insights": "true"})).json()["insights"]
    assert dash["amounts_currency"] == "EUR" and float(dash["invoices_pending_amount"]) == 40
    assert {c["currency"] for c in dash["amounts_by_currency"]} == {"EUR", "IRR"}

    csv = await http.get("/finance/payments.csv", headers=coach.headers)
    assert csv.status_code == 200 and "bank_transfer" in csv.text and "A" in csv.text

    assert (await http.get("/finance/summary", headers=coach.headers, params={"start": "2026-02-01", "end": "2026-01-01"})).status_code == 422


async def test_client_sees_only_own_invoices(http, coach):
    a = await create_portal_client(http, coach, name="A")
    b = await create_portal_client(http, coach, name="B")
    inv_b = await _invoice(http, coach, b.id, 10)
    assert (await http.get(f"/client/invoices/{inv_b['id']}", headers=a.headers)).status_code == 404
    assert (await http.get(f"/client/invoices/{inv_b['id']}/pdf", headers=a.headers)).status_code == 404
    assert (await http.get("/client/invoices", headers=a.headers)).json()["items"] == []


async def test_pdf_renders_periods_and_persian_names(http, coach):
    client = await create_portal_client(http, coach, name="نوید رحیمی")
    inv = await _invoice(http, coach, client.id, 10, invoice_period_start="2026-01-01", invoice_period_end="2026-01-31")
    r = await http.get(f"/invoices/{inv['id']}/pdf", headers=coach.headers)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
