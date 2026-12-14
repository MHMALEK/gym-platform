import csv
from datetime import date
from io import StringIO

from fastapi import APIRouter, HTTPException, Query, Response

from app.api.deps import CurrentCoach, DbSession
from app.schemas.finance import FinanceSummary
from app.services.finance import build_finance_summary

router = APIRouter(prefix="/finance", tags=["finance"])


def _range(start: date | None, end: date | None) -> tuple[date, date, date]:
    today = date.today()
    end = end or today
    start = start or end.replace(day=1)
    if start > end:
        raise HTTPException(status_code=422, detail="start must be on or before end")
    if (end - start).days > 3660:
        raise HTTPException(status_code=422, detail="Range is limited to 10 years")
    return start, end, today


@router.get("/summary", response_model=FinanceSummary)
async def finance_summary(
    coach: CurrentCoach,
    db: DbSession,
    start: date | None = Query(None, description="First day, inclusive. Defaults to the start of this month."),
    end: date | None = Query(None, description="Last day, inclusive. Defaults to today."),
):
    s, e, today = _range(start, end)
    return await build_finance_summary(
        db, coach_id=coach.id, default_currency=coach.default_currency or "USD", start=s, end=e, today=today
    )


@router.get("/payments.csv")
async def export_payments_csv(
    coach: CurrentCoach,
    db: DbSession,
    start: date | None = Query(None),
    end: date | None = Query(None),
):
    s, e, today = _range(start, end)
    summary = await build_finance_summary(
        db, coach_id=coach.id, default_currency=coach.default_currency or "USD", start=s, end=e, today=today
    )
    buf = StringIO()
    w = csv.writer(buf)
    w.writerow(["paid_on", "invoice_reference", "client", "amount", "currency", "method"])
    for p in summary.payments:
        w.writerow([p.paid_at.date().isoformat(), p.reference or p.invoice_id, p.client_name, p.amount or "", p.currency, p.method or ""])
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="payments-{s.isoformat()}-{e.isoformat()}.csv"'},
    )
