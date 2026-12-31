"""Paying invoices online with Stripe and ZarinPal, against in-memory stand-ins for both."""

import hashlib
import hmac
import json
import time
from decimal import Decimal
from urllib.parse import parse_qs

import httpx
import pytest

from app.core.config import settings
from app.services import payment_providers
from app.services.payment_providers import AmountNotSupported, stripe_minor_units, zarinpal_rials
from tests.conftest import create_portal_client


class FakeProviders:
    """Answers like api.stripe.com and payment.zarinpal.com."""

    def __init__(self) -> None:
        self.sessions: dict[str, dict] = {}
        self.authorities: dict[str, dict] = {}
        self.down = False

    def pay_stripe(self, sid: str, *, settled: bool = True) -> None:
        self.sessions[sid].update(
            status="complete",
            payment_status="paid" if settled else "unpaid",
            payment_intent={"id": f"pi_{sid}", "status": "succeeded" if settled else "processing"},
        )

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("down")
        if request.url.host == "api.stripe.com":
            return self._stripe(request)
        assert request.url.host == "payment.zarinpal.com"
        return self._zarinpal(request)

    def _stripe(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer sk_test"
        parts = request.url.path.split("/")[4:]
        if not parts:
            form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
            sid = f"cs_{time.time_ns()}"
            self.sessions[sid] = {"id": sid, "url": f"https://checkout.stripe.com/{sid}", "status": "open",
                                  "payment_status": "unpaid", "payment_intent": None, "form": form}
            return httpx.Response(200, json=self.sessions[sid])
        session = self.sessions[parts[0]]
        if parts[1:] == ["expire"]:
            if session["status"] != "open":
                return httpx.Response(400, json={"error": {"message": "not open"}})
            session["status"] = "expired"
        return httpx.Response(200, json=session)

    def _zarinpal(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["merchant_id"] == "merchant"
        method = request.url.path.rsplit("/", 1)[-1]
        if method == "request.json":
            authority = f"A{time.time_ns()}"
            self.authorities[authority] = {"status": "IN_BANK", **body}
            return httpx.Response(200, json={"data": {"code": 100, "authority": authority}, "errors": []})
        row = self.authorities[body["authority"]]
        if method == "inquiry.json":
            return httpx.Response(200, json={"data": {"code": 100, "status": row["status"]}, "errors": []})
        assert method == "verify.json"
        if body["amount"] != row["amount"]:
            return httpx.Response(200, json={"data": [], "errors": {"code": -50, "message": "amount"}})
        code = 101 if row["status"] == "VERIFIED" else 100
        row["status"] = "VERIFIED"
        return httpx.Response(200, json={"data": {"code": code, "ref_id": 201}, "errors": []})


@pytest.fixture
async def providers(monkeypatch, http, coach) -> FakeProviders:
    fake = FakeProviders()
    monkeypatch.setattr(
        payment_providers, "http_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake))
    )
    email = (await http.get("/me", headers=coach.headers)).json()["email"]
    for key, value in {
        "public_app_url": "https://app.test/",
        "online_payment_coach_emails": email.upper(),
        "stripe_secret_key": "sk_test",
        "stripe_webhook_secret": "whsec_test",
        "zarinpal_merchant_id": "merchant",
    }.items():
        monkeypatch.setattr(settings, key, value)
    return fake


async def _invoice(http, coach, client, amount="80.50", currency="EUR"):
    r = await http.post("/invoices", headers=coach.headers,
                        json={"client_id": client.id, "amount": amount, "currency": currency})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _pay(http, client, invoice_id):
    r = await http.post(f"/client/invoices/{invoice_id}/pay", headers=client.headers)
    assert r.status_code == 200, r.text
    return r.json()


async def _seen(http, client, invoice_id):
    return (await http.get(f"/client/invoices/{invoice_id}", headers=client.headers)).json()


async def _coach_view(http, coach, invoice_id):
    return (await http.get(f"/invoices/{invoice_id}", headers=coach.headers)).json()


async def _webhook(http, session_id, *, secret="whsec_test", at=None, kind="checkout.session.completed"):
    payload = json.dumps({"type": kind, "data": {"object": {"id": session_id}}})
    t = int(at or time.time())
    sig = hmac.new(secret.encode(), f"{t}.{payload}".encode(), hashlib.sha256).hexdigest()
    return await http.post("/payments/stripe/webhook", content=payload,
                           headers={"Stripe-Signature": f"t={t},v0=x,v1={sig}"})


async def test_stripe_payment_confirmed_by_webhook(http, coach, portal_client, providers):
    inv = await _invoice(http, coach, portal_client)
    assert (await _seen(http, portal_client, inv))["can_pay_online"] is True
    out = await _pay(http, portal_client, inv)
    (sid, session), = providers.sessions.items()
    assert out == {"status": "redirect", "checkout_url": session["url"], "invoice_id": inv}
    form = session["form"]
    assert form["line_items[0][price_data][unit_amount]"] == "8050"
    assert form["line_items[0][price_data][currency]"] == "eur"
    assert form["success_url"] == f"https://app.test/client/invoices/{inv}?payment=return"

    # An event alone proves nothing: the session is still open at Stripe.
    assert (await _webhook(http, sid)).status_code == 200
    assert (await _seen(http, portal_client, inv))["status"] == "pending"

    providers.pay_stripe(sid)
    for _ in range(2):  # Stripe may deliver an event twice
        assert (await _webhook(http, sid)).status_code == 200
    seen = await _seen(http, portal_client, inv)
    assert seen["status"] == "paid" and seen["payment_method"] == "online" and not seen["can_pay_online"]
    row = await _coach_view(http, coach, inv)
    assert row["payment_provider"] == "stripe" and row["payment_reference"] == f"pi_{sid}" and not row["internal_notes"]
    pdf = await http.get(f"/client/invoices/{inv}/pdf", headers=portal_client.headers)
    assert pdf.status_code == 200
    summary = (await http.get("/finance/summary", headers=coach.headers)).json()
    assert [p["method"] for p in summary["payments"]] == ["online"]
    assert (await _pay(http, portal_client, inv))["status"] == "paid"


async def test_webhook_rejects_forged_and_old_signatures(http, coach, portal_client, providers):
    inv = await _invoice(http, coach, portal_client)
    await _pay(http, portal_client, inv)
    sid = next(iter(providers.sessions))
    providers.pay_stripe(sid)
    assert (await _webhook(http, sid, secret="wrong")).status_code == 400
    assert (await _webhook(http, sid, at=time.time() - 3600)).status_code == 400
    assert (await http.post("/payments/stripe/webhook", content="{}")).status_code == 400
    assert (await _seen(http, portal_client, inv))["status"] == "pending"
    assert (await _webhook(http, "cs_someone_elses")).status_code == 200
    providers.down = True
    assert (await _webhook(http, sid)).status_code == 502  # so Stripe retries


async def test_return_without_webhook_and_page_reuse(http, coach, portal_client, providers):
    inv = await _invoice(http, coach, portal_client)
    first = await _pay(http, portal_client, inv)
    assert (await _pay(http, portal_client, inv))["checkout_url"] == first["checkout_url"]
    assert len(providers.sessions) == 1
    assert (await _seen(http, portal_client, inv))["online_payment"] == "open"
    providers.pay_stripe(next(iter(providers.sessions)))
    # Pressing "pay" again after paying must not charge twice.
    assert (await _pay(http, portal_client, inv))["status"] == "paid"
    r = await http.post(f"/client/invoices/{inv}/sync-payment", headers=portal_client.headers)
    assert r.json()["status"] == "paid"


async def test_slow_bank_payment(http, coach, portal_client, providers):
    inv = await _invoice(http, coach, portal_client)
    await _pay(http, portal_client, inv)
    sid = next(iter(providers.sessions))
    providers.pay_stripe(sid, settled=False)
    await _webhook(http, sid)
    seen = await _seen(http, portal_client, inv)
    assert seen["status"] == "pending" and seen["online_payment"] == "processing"
    assert (await _pay(http, portal_client, inv))["status"] == "processing"
    assert (await http.delete(f"/invoices/{inv}", headers=coach.headers)).status_code == 409
    providers.sessions[sid]["payment_intent"]["status"] = "requires_payment_method"
    await _webhook(http, sid, kind="checkout.session.async_payment_failed")
    assert (await _pay(http, portal_client, inv))["status"] == "redirect"
    assert len(providers.sessions) == 2


async def test_coach_changes_close_the_open_checkout(http, coach, portal_client, providers):
    inv = await _invoice(http, coach, portal_client)
    await _pay(http, portal_client, inv)
    # Unrelated edits leave it open; a new amount closes it.
    await http.patch(f"/invoices/{inv}", headers=coach.headers, json={"notes": "x", "status": "pending", "amount": 80.5})
    assert [s["status"] for s in providers.sessions.values()] == ["open"]
    await http.patch(f"/invoices/{inv}", headers=coach.headers, json={"amount": 90})
    assert [s["status"] for s in providers.sessions.values()] == ["expired"]
    await _pay(http, portal_client, inv)
    r = await http.post(f"/invoices/{inv}/record-payment", headers=coach.headers, json={"method": "cash"})
    assert r.status_code == 200
    assert {s["status"] for s in providers.sessions.values()} == {"expired"}


async def test_client_pays_just_before_coach_records_cash(http, coach, portal_client, providers):
    inv = await _invoice(http, coach, portal_client)
    await _pay(http, portal_client, inv)
    providers.pay_stripe(next(iter(providers.sessions)))
    r = await http.post(f"/invoices/{inv}/record-payment", headers=coach.headers, json={"method": "cash"})
    assert r.status_code == 409
    assert (await _coach_view(http, coach, inv))["payment_method"] == "online"


async def test_payment_after_cash_is_flagged_for_the_coach_only(http, coach, portal_client, providers):
    inv = await _invoice(http, coach, portal_client)
    await _pay(http, portal_client, inv)
    sid = next(iter(providers.sessions))
    providers.down = True  # the checkout can't be closed, but the coach isn't blocked
    r = await http.post(f"/invoices/{inv}/record-payment", headers=coach.headers, json={"method": "cash"})
    assert r.status_code == 200
    providers.down = False
    providers.pay_stripe(sid)
    await _webhook(http, sid)
    row = await _coach_view(http, coach, inv)
    assert row["payment_method"] == "cash" and f"pi_{sid}" in row["internal_notes"]
    assert "internal_notes" not in await _seen(http, portal_client, inv)


async def test_zarinpal_payment(http, coach, portal_client, providers):
    inv = await _invoice(http, coach, portal_client, "2500000", "IRT")
    out = await _pay(http, portal_client, inv)
    (authority, row), = providers.authorities.items()
    assert out["checkout_url"] == f"https://payment.zarinpal.com/pg/StartPay/{authority}"
    assert row["amount"] == 25_000_000 and row["currency"] == "IRR"
    assert row["callback_url"] == "https://app.test/api/v1/payments/zarinpal/callback"

    # Whatever the callback URL claims, only ZarinPal's own answer counts.
    cb = {"Authority": authority, "Status": "OK"}
    r = await http.get("/payments/zarinpal/callback", params=cb)
    assert r.status_code == 303
    assert r.headers["location"] == f"https://app.test/client/invoices/{inv}?payment=return"
    assert (await _seen(http, portal_client, inv))["status"] == "pending"

    row["status"] = "PAID"
    for _ in range(2):
        await http.get("/payments/zarinpal/callback", params=cb)
    assert row["status"] == "VERIFIED"
    view = await _coach_view(http, coach, inv)
    assert view["status"] == "paid" and view["payment_provider"] == "zarinpal" and view["payment_reference"] == "201"
    r = await http.get("/payments/zarinpal/callback", params={"Authority": "nope"})
    assert r.headers["location"] == "https://app.test/client/invoices"


async def test_zarinpal_not_confirmed_when_invoice_no_longer_due(http, coach, portal_client, providers):
    inv = await _invoice(http, coach, portal_client, "500000", "IRR")
    await _pay(http, portal_client, inv)
    (authority, row), = providers.authorities.items()
    await http.post(f"/invoices/{inv}/record-payment", headers=coach.headers, json={"method": "cash"})
    row["status"] = "PAID"
    await http.get("/payments/zarinpal/callback", params={"Authority": authority, "Status": "OK"})
    assert row["status"] == "PAID"  # unconfirmed, so ZarinPal returns the money
    view = await _coach_view(http, coach, inv)
    assert view["payment_method"] == "cash" and view["internal_notes"] is None


async def test_reverting_an_online_payment(http, coach, portal_client, providers):
    inv = await _invoice(http, coach, portal_client)
    await _pay(http, portal_client, inv)
    sid = next(iter(providers.sessions))
    providers.pay_stripe(sid)
    await _webhook(http, sid)
    r = await http.post(f"/invoices/{inv}/revert-payment", headers=coach.headers)
    assert r.json()["status"] == "pending" and r.json()["external_payment_id"] is None
    await _webhook(http, sid)  # a late duplicate must not mark it paid again
    assert (await _seen(http, portal_client, inv))["status"] == "pending"


async def test_only_the_account_owner_and_configured_currencies(
    http, coach, other_coach, portal_client, providers, monkeypatch
):
    stranger = await create_portal_client(http, other_coach)
    theirs = await _invoice(http, other_coach, stranger)
    assert (await _seen(http, stranger, theirs))["can_pay_online"] is False
    assert (await http.post(f"/client/invoices/{theirs}/pay", headers=stranger.headers)).status_code == 409
    mine = await _invoice(http, coach, portal_client)
    assert (await http.post(f"/client/invoices/{mine}/pay", headers=stranger.headers)).status_code == 404
    assert (await http.post(f"/client/invoices/{mine}/sync-payment", headers=stranger.headers)).status_code == 404

    me = (await http.get("/me", headers=coach.headers)).json()
    assert me["online_payment_currencies"] == ["IRR", "IRT", "*"]
    assert (await http.get("/me", headers=other_coach.headers)).json()["online_payment_currencies"] == []
    monkeypatch.setattr(settings, "zarinpal_merchant_id", "")
    rial = await _invoice(http, coach, portal_client, "500000", "IRR")
    assert (await _seen(http, portal_client, rial))["can_pay_online"] is False
    assert not providers.sessions and not providers.authorities


def test_amount_units():
    assert stripe_minor_units(Decimal("10.99"), "USD") == 1099
    assert stripe_minor_units(Decimal("500.00"), "JPY") == 500
    assert stripe_minor_units(Decimal("5.00"), "ISK") == 500
    assert stripe_minor_units(Decimal("1.25"), "KWD") == 1250
    assert zarinpal_rials(Decimal("1000.00"), "IRT") == 10000
    with pytest.raises(AmountNotSupported):
        stripe_minor_units(Decimal("500.50"), "JPY")
    with pytest.raises(AmountNotSupported):
        zarinpal_rials(Decimal("10.55"), "IRR")
