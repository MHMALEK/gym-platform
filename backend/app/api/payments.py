"""Endpoints the payment providers call. No sign-in: neither trusts what the caller says was paid."""

import logging

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DbSession
from app.core.config import settings
from app.models.coach import Coach
from app.schemas.invoice import StartPaymentResponse
from app.services.online_payments import NotPayable, invoice_return_url, start_payment, sync_checkout
from app.services.payment_providers import AmountNotSupported, ProviderError, stripe_event_session_id

router = APIRouter(prefix="/payments", tags=["payments"])
logger = logging.getLogger(__name__)


async def start_payment_response(db: AsyncSession, invoice_id: int, coach: Coach) -> StartPaymentResponse:
    """start_payment with its failures as HTTP errors. Shared by the client and coach endpoints."""
    try:
        out = await start_payment(db, invoice_id, coach)
    except NotPayable as e:
        raise HTTPException(status_code=409, detail="This invoice can't be paid online") from e
    except AmountNotSupported as e:
        raise HTTPException(status_code=422, detail="The payment provider can't charge this amount") from e
    except ProviderError as e:
        logger.warning("Could not start a payment for invoice %s: %s", invoice_id, e)
        raise HTTPException(status_code=502, detail="The payment provider can't be reached right now") from e
    return StartPaymentResponse(status=out.status, checkout_url=out.checkout_url, invoice_id=invoice_id)


@router.post("/stripe/webhook")
async def stripe_webhook(
    request: Request,
    db: DbSession,
    stripe_signature: str = Header("", alias="Stripe-Signature"),
):
    if not settings.stripe_webhook_secret:
        raise HTTPException(status_code=503, detail="Stripe is not configured")
    try:
        session_id = stripe_event_session_id(await request.body(), stripe_signature)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise HTTPException(status_code=400, detail="Invalid webhook") from e
    if session_id is not None:
        try:
            await sync_checkout(db, "stripe", session_id)
        except ProviderError as e:
            # An error status makes Stripe deliver the event again later.
            logger.warning("Stripe webhook for %s failed: %s", session_id, e)
            raise HTTPException(status_code=502, detail="Could not read the session from Stripe") from e
    return {"received": True}


@router.get("/zarinpal/callback")
async def zarinpal_callback(db: DbSession, authority: str = Query("", alias="Authority", max_length=255)):
    """The payer lands here from ZarinPal; confirm the payment, then send them back to the invoice."""
    if not settings.public_app_base:
        raise HTTPException(status_code=503, detail="ZarinPal is not configured")
    invoice_id = None
    try:
        checkout = await sync_checkout(db, "zarinpal", authority)
        invoice_id = checkout.invoice_id if checkout else None
    except ProviderError as e:
        # The invoice page asks again.
        logger.warning("ZarinPal callback for %s failed: %s", authority, e)
    return RedirectResponse(invoice_return_url(invoice_id), status_code=303)
