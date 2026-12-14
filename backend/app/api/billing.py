import hmac

from fastapi import APIRouter, Header, HTTPException, status

from app.api.deps import DbSession
from app.core.config import settings
from app.services.invoice_billing import run_renewal_invoices_for_all_coaches

router = APIRouter(prefix="/billing", tags=["billing"])


def _authorized(x_billing_secret: str | None, authorization: str | None) -> bool:
    if settings.billing_cron_secret and x_billing_secret:
        if hmac.compare_digest(x_billing_secret, settings.billing_cron_secret):
            return True
    if settings.cron_secret and authorization:
        if hmac.compare_digest(authorization, f"Bearer {settings.cron_secret}"):
            return True
    return False


# GET is what Vercel Cron sends (with Authorization: Bearer $CRON_SECRET); POST stays for manual runs.
@router.api_route("/run-renewals", methods=["GET", "POST"])
async def run_renewals(
    db: DbSession,
    x_billing_secret: str | None = Header(None, alias="X-Billing-Secret"),
    authorization: str | None = Header(None),
):
    if not settings.billing_cron_secret and not settings.cron_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Billing cron is not configured (set CRON_SECRET or BILLING_CRON_SECRET)",
        )
    if not _authorized(x_billing_secret, authorization):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid billing secret")
    result = await run_renewal_invoices_for_all_coaches(db)
    await db.commit()
    return result
