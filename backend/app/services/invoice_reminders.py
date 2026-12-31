"""Daily invoice reminders to clients' phones."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.client_device_token import ClientDeviceToken
from app.models.invoice import Invoice
from app.services.push import Push, client_devices, send_to_client_devices

DUE_SOON_DAYS = 3
# Older debts are not worth a surprise push the first time a client installs the app.
OVERDUE_DAYS = 7


def _stage(due: date, today: date) -> tuple[str, str]:
    """(stage, what is true of the invoice today). Each stage is sent once."""
    days = (due - today).days
    if days < 0:
        return "overdue", f"was due on {due.isoformat()} and is not paid yet"
    if days == 0:
        return "today", "is due today"
    return "soon", "is due tomorrow" if days == 1 else f"is due in {days} days"


async def send_invoice_reminders(db: AsyncSession, *, today: date | None = None) -> int:
    """Remind once shortly before the due date, once on the day and once after it."""
    today = today or date.today()
    invoices = (
        await db.execute(
            select(Invoice).where(
                Invoice.status.in_(("pending", "overdue")),
                Invoice.due_date >= today - timedelta(days=OVERDUE_DAYS),
                Invoice.due_date <= today + timedelta(days=DUE_SOON_DAYS),
                Invoice.client_id.in_(select(ClientDeviceToken.client_id)),
            )
        )
    ).scalars().all()
    devices: dict[int, list[ClientDeviceToken]] = {}
    for d in await client_devices(db, sorted({inv.client_id for inv in invoices})):
        devices.setdefault(d.client_id, []).append(d)

    outbox: list[tuple[ClientDeviceToken, Push]] = []
    for inv in invoices:
        if inv.client_id not in devices or inv.due_date is None:
            continue
        stage, text = _stage(inv.due_date, today)
        # The due date is part of the mark, so moving it starts the reminders again.
        mark = f"{stage}:{inv.due_date.isoformat()}"
        claimed = await db.execute(
            update(Invoice)
            .where(Invoice.id == inv.id, or_(Invoice.reminder_mark.is_(None), Invoice.reminder_mark != mark))
            .values(reminder_mark=mark, updated_at=Invoice.updated_at)
        )
        if claimed.rowcount == 0:
            continue
        ref = inv.reference or f"#{inv.id}"
        push = Push(title="Invoice reminder", body=f"Invoice {ref} {text}.", kind="invoice", url=f"/invoices/{inv.id}")
        outbox += [(d, push) for d in devices[inv.client_id]]
    # Marked before sending: if the run is repeated, a client misses a reminder rather than getting it twice.
    await db.commit()
    return (await send_to_client_devices(db, outbox)).sent
