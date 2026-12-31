from fastapi import APIRouter, Depends

from app.api.deps import DbSession, require_cron_secret
from app.services.invoice_billing import run_renewal_invoices_for_all_coaches

router = APIRouter(prefix="/billing", tags=["billing"])


# GET is what Vercel Cron sends (with Authorization: Bearer $CRON_SECRET); POST stays for manual runs.
@router.api_route("/run-renewals", methods=["GET", "POST"], dependencies=[Depends(require_cron_secret)])
async def run_renewals(db: DbSession):
    result = await run_renewal_invoices_for_all_coaches(db)
    await db.commit()
    return result
