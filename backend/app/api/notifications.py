from fastapi import APIRouter, Depends

from app.api.deps import DbSession, require_cron_secret
from app.services.invoice_reminders import send_invoice_reminders
from app.services.push import drop_dead_devices

router = APIRouter(prefix="/notifications", tags=["notifications"])


# Called once a day by Vercel Cron (GET); POST is for manual runs.
@router.api_route("/run-daily", methods=["GET", "POST"], dependencies=[Depends(require_cron_secret)])
async def run_daily(db: DbSession) -> dict[str, int]:
    dropped = await drop_dead_devices(db)
    sent = await send_invoice_reminders(db)
    return {"invoice_reminders_sent": sent, "devices_dropped": dropped}
