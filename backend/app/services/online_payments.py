"""Pay an invoice online: start a checkout, settle it, and keep it in step with manual changes.

Every function locks the invoice row first, so a webhook, the payer's return and a coach recording
cash at the same moment are handled one after the other.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.coach import Coach
from app.models.invoice import Invoice
from app.models.payment_checkout import PaymentCheckout
from app.services.invoice_events import emit_invoice_event
from app.services.invoice_rules import unpaid_invoice_statuses
from app.services.payment_providers import PROVIDERS, PaymentProvider, ProviderError, provider_for_currency

logger = logging.getLogger(__name__)

ONLINE_METHOD = "online"
# Hand out an open checkout again only while the payer still has time to finish it.
_REUSE_FOR = timedelta(minutes=50)


class NotPayable(Exception):
    """This invoice can't be paid online."""


class PaymentInProgress(Exception):
    """The client has paid, or is paying, this invoice online."""


@dataclass(frozen=True)
class StartResult:
    status: Literal["redirect", "paid", "processing"]
    checkout_url: str | None = None


def online_payments_enabled(coach: Coach) -> bool:
    """Payments go to the one provider account in the settings, so only its owner's clients may pay."""
    return bool(settings.public_app_base) and coach.email.strip().lower() in settings.online_payment_coaches


def online_payment_currencies(coach: Coach) -> list[str]:
    """What the coach can be paid in online: "IRR"/"IRT" for ZarinPal, "*" for everything else (Stripe)."""
    if not online_payments_enabled(coach):
        return []
    return [c for c in ("IRR", "IRT", "*") if provider_for_currency(c) is not None]


def _provider_for(invoice: Invoice, coach: Coach) -> PaymentProvider | None:
    if invoice.status not in unpaid_invoice_statuses() or not invoice.amount or invoice.amount <= 0:
        return None
    if not online_payments_enabled(coach):
        return None
    return provider_for_currency(invoice.currency)


def can_pay_online(invoice: Invoice, coach: Coach) -> bool:
    return _provider_for(invoice, coach) is not None


async def _lock_invoice(db: AsyncSession, invoice_id: int) -> Invoice | None:
    result = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id).with_for_update().execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def _live_checkouts(db: AsyncSession, invoice_id: int) -> list[PaymentCheckout]:
    result = await db.execute(
        select(PaymentCheckout)
        .where(PaymentCheckout.invoice_id == invoice_id, PaymentCheckout.status.in_(("open", "processing")))
        .order_by(PaymentCheckout.id)
        .execution_options(populate_existing=True)
    )
    return list(result.scalars().all())


async def live_payment_state(db: AsyncSession, invoice_id: int) -> str | None:
    """ "processing", "open" (a checkout was started), or None."""
    states = {c.status for c in await _live_checkouts(db, invoice_id)}
    return "processing" if "processing" in states else "open" if states else None


async def _settle(db: AsyncSession, checkout: PaymentCheckout, invoice: Invoice | None) -> None:
    """Bring one checkout, and its (locked) invoice, up to date with the provider. Does not commit."""
    if checkout.status == "paid":
        return
    provider = PROVIDERS[checkout.provider]
    ask = {"amount": checkout.amount, "currency": checkout.currency}
    result = await provider.fetch(checkout.external_id, **ask)
    matches = (
        invoice is not None
        and invoice.status in unpaid_invoice_statuses()
        and invoice.amount == checkout.amount
        and invoice.currency.upper() == checkout.currency
    )
    if result.state == "authorized":
        if not matches:
            # Left unconfirmed on purpose: the money goes back to the payer.
            checkout.status = "closed"
            return
        result = await provider.confirm(checkout.external_id, **ask)
    if result.state != "paid":
        checkout.status = result.state
        return

    now = datetime.now(timezone.utc)
    checkout.status = "paid"
    checkout.payment_id = result.payment_id
    checkout.paid_at = now
    if invoice is not None and matches:
        invoice.status = "paid"
        invoice.paid_at = now
        invoice.payment_method = ONLINE_METHOD
        invoice.payment_provider = checkout.provider
        invoice.external_payment_id = checkout.external_id
        invoice.payment_reference = result.payment_id
        invoice.payment_note = None
        emit_invoice_event(
            "invoice_marked_paid",
            {"invoice_id": invoice.id, "client_id": invoice.client_id, "method": ONLINE_METHOD},
        )
        return
    logger.error(
        "Online payment %s %s (%s %s) does not match invoice %s; it may need a refund",
        checkout.provider, result.payment_id, checkout.amount, checkout.currency, checkout.invoice_id,
    )
    if invoice is not None:
        note = (
            f"Check this: the client also paid {checkout.amount} {checkout.currency} online on {now:%Y-%m-%d} "
            f"({checkout.provider} {result.payment_id}) after the invoice had changed. It may need a refund."
        )
        invoice.internal_notes = f"{invoice.internal_notes}\n{note}" if invoice.internal_notes else note


async def sync_checkout(db: AsyncSession, provider: str, external_id: str) -> PaymentCheckout | None:
    """Settle the checkout a webhook or callback is about. None if it isn't ours."""
    by_ref = select(PaymentCheckout).where(
        PaymentCheckout.provider == provider, PaymentCheckout.external_id == external_id
    )
    checkout = (await db.execute(by_ref)).scalar_one_or_none()
    if checkout is None:
        return None
    invoice = await _lock_invoice(db, checkout.invoice_id) if checkout.invoice_id is not None else None
    await db.execute(by_ref.with_for_update().execution_options(populate_existing=True))
    await _settle(db, checkout, invoice)
    await db.commit()
    return checkout


async def sync_invoice(db: AsyncSession, invoice_id: int) -> None:
    """Settle whatever online payments of this invoice are still undecided."""
    invoice = await _lock_invoice(db, invoice_id)
    for checkout in await _live_checkouts(db, invoice_id):
        await _settle(db, checkout, invoice)
    await db.commit()


async def _close(db: AsyncSession, checkout: PaymentCheckout, invoice: Invoice) -> None:
    try:
        await PROVIDERS[checkout.provider].close(checkout.external_id)
        checkout.status = "closed"
    except ProviderError:
        # Most likely it was paid or expired a moment ago.
        await _settle(db, checkout, invoice)
        if checkout.status == "open":
            raise


async def start_payment(db: AsyncSession, invoice_id: int, coach: Coach) -> StartResult:
    """Return the page where this invoice can be paid, never leaving two payable pages open."""
    invoice = await _lock_invoice(db, invoice_id)
    if invoice is None:
        raise NotPayable
    reuse: PaymentCheckout | None = None
    for checkout in await _live_checkouts(db, invoice_id):
        await _settle(db, checkout, invoice)
        if checkout.status == "open":
            fresh = datetime.now(timezone.utc).replace(tzinfo=None) - checkout.created_at < _REUSE_FOR
            same = invoice.amount == checkout.amount and invoice.currency.upper() == checkout.currency
            if PROVIDERS[checkout.provider].reusable and fresh and same and reuse is None:
                reuse = checkout
            else:
                await _close(db, checkout, invoice)
        if checkout.status == "processing":
            await db.commit()
            return StartResult("processing")
    if invoice.status == "paid":
        await db.commit()
        return StartResult("paid")

    provider = _provider_for(invoice, coach)
    if provider is None or invoice.amount is None:
        await db.commit()
        raise NotPayable
    if reuse is not None:
        url = reuse.checkout_url
        await db.commit()
        return StartResult("redirect", url)

    created = await provider.create(
        amount=invoice.amount,
        currency=invoice.currency.upper(),
        description=f"{coach.name}: {invoice.reference or f'#{invoice.id}'}",
        return_url=invoice_return_url(invoice.id),
    )
    db.add(
        PaymentCheckout(
            invoice_id=invoice.id,
            provider=provider.name,
            external_id=created.external_id,
            checkout_url=created.url,
            amount=invoice.amount,
            currency=invoice.currency.upper(),
            status="open",
        )
    )
    await db.commit()
    return StartResult("redirect", created.url)


def invoice_return_url(invoice_id: int | None) -> str:
    if invoice_id is None:
        return f"{settings.public_app_base}/client/invoices"
    return f"{settings.public_app_base}/client/invoices/{invoice_id}?payment=return"


async def close_before_change(db: AsyncSession, invoice_id: int, *, deleting: bool = False) -> None:
    """Call before a coach records a payment, or changes, cancels or deletes an unpaid invoice.

    Raises PaymentInProgress if the client turns out to have paid already. If the provider can't be
    reached the coach is not blocked: a late payment is then flagged in the invoice's internal notes.
    """
    invoice = await _lock_invoice(db, invoice_id)
    if invoice is None or invoice.status not in unpaid_invoice_statuses():
        return
    for checkout in await _live_checkouts(db, invoice_id):
        try:
            await _settle(db, checkout, invoice)
            if checkout.status == "open":
                await _close(db, checkout, invoice)
        except ProviderError as e:
            logger.warning("Could not close checkout %s of invoice %s: %s", checkout.id, invoice_id, e)
            if deleting:
                raise PaymentInProgress from e
        if invoice.status == "paid" or (deleting and checkout.status == "processing"):
            await db.commit()
            raise PaymentInProgress
