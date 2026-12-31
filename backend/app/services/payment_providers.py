"""Stripe and ZarinPal: create a hosted checkout, ask what became of it, close it.

Both follow the same steps, so the rest of the app never talks to a provider directly.
See services/online_payments.py for the invoice side.
"""

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal, Protocol

import httpx

from app.core.config import settings

TIMEOUT_S = 15.0

# "authorized": the payer has paid, but the money is only kept if we confirm it (ZarinPal).
State = Literal["open", "processing", "authorized", "paid", "closed"]


class ProviderError(Exception):
    """The provider could not be reached or refused the request."""


class AmountNotSupported(Exception):
    """The provider cannot charge this amount."""


@dataclass(frozen=True)
class NewCheckout:
    external_id: str
    url: str


@dataclass(frozen=True)
class CheckoutState:
    state: State
    payment_id: str | None = None


class PaymentProvider(Protocol):
    name: str
    # True when an open checkout's URL can be handed out again.
    reusable: bool

    async def create(self, *, amount: Decimal, currency: str, description: str, return_url: str) -> NewCheckout: ...

    async def fetch(self, external_id: str, *, amount: Decimal, currency: str) -> CheckoutState: ...

    async def confirm(self, external_id: str, *, amount: Decimal, currency: str) -> CheckoutState:
        """Keep the money of an "authorized" checkout."""
        ...

    async def close(self, external_id: str) -> None: ...


def http_client() -> httpx.AsyncClient:
    """Separate function so tests can swap the transport."""
    return httpx.AsyncClient(timeout=TIMEOUT_S)


async def _request(method: str, url: str, **kwargs: Any) -> tuple[int, dict[str, Any]]:
    try:
        async with http_client() as client:
            res = await client.request(method, url, **kwargs)
        body = res.json()
    except (httpx.HTTPError, ValueError) as e:
        raise ProviderError(f"{type(e).__name__} calling the payment provider") from e
    if not isinstance(body, dict):
        raise ProviderError("Unexpected response from the payment provider")
    return res.status_code, body


# --- Stripe -----------------------------------------------------------------

# https://docs.stripe.com/currencies (ISK and UGX are sent as two-decimal, but must be whole).
_ZERO_DECIMAL = frozenset("BIF CLP DJF GNF JPY KMF KRW MGA PYG RWF VND VUV XAF XOF XPF".split())
_THREE_DECIMAL = frozenset("BHD JOD KWD OMR TND".split())
_WHOLE_ONLY = _ZERO_DECIMAL | {"ISK", "UGX"}
_STRIPE_EVENTS = frozenset(
    {
        "checkout.session.completed",
        "checkout.session.async_payment_succeeded",
        "checkout.session.async_payment_failed",
        "checkout.session.expired",
    }
)
SIGNATURE_TOLERANCE_S = 300


def stripe_minor_units(amount: Decimal, currency: str) -> int:
    if currency in _WHOLE_ONLY and amount != amount.to_integral_value():
        raise AmountNotSupported(f"{currency} amounts must be whole numbers")
    exponent = 0 if currency in _ZERO_DECIMAL else 3 if currency in _THREE_DECIMAL else 2
    return int((amount * 10**exponent).to_integral_value())


def stripe_event_session_id(payload: bytes, signature_header: str) -> str | None:
    """Session id of a signed Checkout event, None for other events. ValueError if not from Stripe.

    https://docs.stripe.com/webhooks#verify-manually
    """
    timestamp = ""
    signatures: list[str] = []
    for part in signature_header.split(","):
        key, _, value = part.strip().partition("=")
        if key == "t":
            timestamp = value
        elif key == "v1":
            signatures.append(value)
    if not timestamp.isdigit() or abs(time.time() - int(timestamp)) > SIGNATURE_TOLERANCE_S:
        raise ValueError("Missing or expired signature")
    expected = hmac.new(
        settings.stripe_webhook_secret.encode(), timestamp.encode() + b"." + payload, hashlib.sha256
    ).hexdigest()
    if not any(hmac.compare_digest(expected.encode(), s.encode()) for s in signatures):
        raise ValueError("Signature mismatch")
    event = json.loads(payload)
    if event.get("type") not in _STRIPE_EVENTS:
        return None
    return str(event["data"]["object"]["id"])


class StripeProvider:
    name = "stripe"
    reusable = True
    _base = "https://api.stripe.com/v1/checkout/sessions"
    # Stripe's minimum is 30 minutes. Short, so a link left open can't be paid much later.
    _lifetime_s = 60 * 60

    async def _call(self, method: str, path: str = "", **kwargs: Any) -> dict[str, Any]:
        status, body = await _request(
            method,
            self._base + path,
            headers={
                "Authorization": f"Bearer {settings.stripe_secret_key}",
                "Stripe-Version": "2026-12-16.endive",
            },
            **kwargs,
        )
        if status >= 400:
            error = body.get("error") or {}
            if error.get("code") in {"amount_too_small", "amount_too_large"}:
                raise AmountNotSupported(str(error.get("message")))
            raise ProviderError(f"Stripe {status}: {error.get('message')}")
        return body

    async def create(self, *, amount: Decimal, currency: str, description: str, return_url: str) -> NewCheckout:
        body = await self._call(
            "POST",
            data={
                "mode": "payment",
                "line_items[0][quantity]": "1",
                "line_items[0][price_data][currency]": currency.lower(),
                "line_items[0][price_data][unit_amount]": str(stripe_minor_units(amount, currency)),
                "line_items[0][price_data][product_data][name]": description[:250],
                "payment_intent_data[description]": description[:250],
                "success_url": return_url,
                "cancel_url": return_url,
                "expires_at": str(int(time.time()) + self._lifetime_s),
            },
        )
        return NewCheckout(external_id=body["id"], url=body["url"])

    async def fetch(self, external_id: str, *, amount: Decimal, currency: str) -> CheckoutState:
        body = await self._call("GET", f"/{external_id}", params={"expand[]": "payment_intent"})
        intent = body.get("payment_intent") or {}
        if body.get("payment_status") == "paid":
            return CheckoutState("paid", intent.get("id"))
        if body.get("status") == "open":
            return CheckoutState("open")
        # Bank debits settle days after checkout, and can still fail.
        if body.get("status") == "complete" and intent.get("status") == "processing":
            return CheckoutState("processing")
        return CheckoutState("closed")

    async def confirm(self, external_id: str, *, amount: Decimal, currency: str) -> CheckoutState:
        return await self.fetch(external_id, amount=amount, currency=currency)

    async def close(self, external_id: str) -> None:
        await self._call("POST", f"/{external_id}/expire")


# --- ZarinPal ---------------------------------------------------------------

ZARINPAL_CURRENCIES = frozenset({"IRR", "IRT"})


def zarinpal_rials(amount: Decimal, currency: str) -> int:
    """Always talk rial: the verify call takes no currency, so toman there would be ambiguous."""
    rials = amount * 10 if currency == "IRT" else amount
    if rials != rials.to_integral_value():
        raise AmountNotSupported("Rial amounts must be whole numbers")
    return int(rials)


class ZarinpalProvider:
    """https://www.zarinpal.com/docs/paymentGateway/

    There are no webhooks: the payer comes back to our callback and we confirm. A payment that is
    never confirmed is returned to the payer by ZarinPal.
    """

    name = "zarinpal"
    reusable = False

    @property
    def _base(self) -> str:
        return f"https://{'sandbox' if settings.zarinpal_sandbox else 'payment'}.zarinpal.com/pg"

    async def _call(self, method: str, payload: dict[str, Any]) -> tuple[int | None, dict[str, Any]]:
        _, body = await _request(
            "POST",
            f"{self._base}/v4/payment/{method}.json",
            json={"merchant_id": settings.zarinpal_merchant_id, **payload},
            headers={"Accept": "application/json"},
        )
        data = body.get("data")
        if isinstance(data, dict) and data.get("code") is not None:
            return int(data["code"]), data
        errors = body.get("errors")
        if isinstance(errors, dict) and isinstance(errors.get("code"), int):
            return errors["code"], errors
        raise ProviderError(f"ZarinPal {method} failed: {body.get('message') or errors}")

    async def create(self, *, amount: Decimal, currency: str, description: str, return_url: str) -> NewCheckout:
        rials = zarinpal_rials(amount, currency)
        code, data = await self._call(
            "request",
            {
                "amount": rials,
                "currency": "IRR",
                "description": description[:500],
                "callback_url": f"{settings.public_app_base}{settings.api_v1_prefix}/payments/zarinpal/callback",
                # Only our confirm() keeps the money, whatever the panel's default is.
                "metadata": {"auto_verify": False},
            },
        )
        if code == -41:
            raise AmountNotSupported("Above ZarinPal's limit")
        if code != 100:
            raise ProviderError(f"ZarinPal request {code}: {data.get('message')}")
        authority = str(data["authority"])
        return NewCheckout(external_id=authority, url=f"{self._base}/StartPay/{authority}")

    async def fetch(self, external_id: str, *, amount: Decimal, currency: str) -> CheckoutState:
        code, data = await self._call("inquiry", {"authority": external_id})
        if code != 100:
            raise ProviderError(f"ZarinPal inquiry {code}: {data.get('message')}")
        status = data.get("status")
        if status == "PAID":
            return CheckoutState("authorized")
        if status == "VERIFIED":
            return await self.confirm(external_id, amount=amount, currency=currency)
        if status == "IN_BANK":
            return CheckoutState("open")
        return CheckoutState("closed")

    async def confirm(self, external_id: str, *, amount: Decimal, currency: str) -> CheckoutState:
        code, data = await self._call(
            "verify", {"amount": zarinpal_rials(amount, currency), "authority": external_id}
        )
        # 101: already confirmed by an earlier call.
        if code in (100, 101):
            return CheckoutState("paid", str(data.get("ref_id") or external_id))
        if code == -51:
            return CheckoutState("closed")
        raise ProviderError(f"ZarinPal verify {code}: {data.get('message')}")

    async def close(self, external_id: str) -> None:
        """Nothing to call: a payment we don't confirm goes back to the payer."""


STRIPE = StripeProvider()
ZARINPAL = ZarinpalProvider()
PROVIDERS: dict[str, PaymentProvider] = {p.name: p for p in (STRIPE, ZARINPAL)}


def provider_for_currency(currency: str) -> PaymentProvider | None:
    """The configured provider that can charge this currency."""
    if currency.upper() in ZARINPAL_CURRENCIES:
        return ZARINPAL if settings.zarinpal_merchant_id else None
    return STRIPE if settings.stripe_secret_key and settings.stripe_webhook_secret else None
