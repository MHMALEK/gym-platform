"""Coach accounting: totals, monthly revenue, aging and payments. Amounts never mix currencies."""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.client import Client
from app.models.invoice import Invoice
from app.schemas.finance import AgingBuckets, CurrencyTotals, FinanceSummary, MonthAmount, PaymentRow

UNPAID = ("pending", "overdue")


def _month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _months_back(end: date, count: int) -> list[str]:
    y, m = end.year, end.month
    out = []
    for _ in range(count):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


def _issued_on(inv: Invoice) -> date:
    """The billing date: start of the billed period when set, else when the invoice was created."""
    return inv.invoice_period_start or inv.created_at.date()


async def _coach_invoices(db: AsyncSession, coach_id: int) -> list[tuple[Invoice, str]]:
    rows = await db.execute(
        select(Invoice, Client.name)
        .join(Client, Client.id == Invoice.client_id)
        .where(Client.coach_id == coach_id)
    )
    return [(inv, name) for inv, name in rows.all()]


async def build_finance_summary(
    db: AsyncSession, *, coach_id: int, default_currency: str, start: date, end: date, today: date
) -> FinanceSummary:
    rows = await _coach_invoices(db, coach_id)
    totals: dict[str, CurrencyTotals] = {}
    aging: dict[str, AgingBuckets] = {}
    months = _months_back(end, 12)
    month_set = set(months)
    by_month: dict[tuple[str, str], MonthAmount] = {}
    payments: list[PaymentRow] = []

    def t(cur: str) -> CurrencyTotals:
        return totals.setdefault(cur, CurrencyTotals(currency=cur))

    for inv, client_name in rows:
        cur = inv.currency or default_currency
        amount = inv.amount or Decimal(0)
        if inv.status == "cancelled":
            continue
        issued = _issued_on(inv)
        if start <= issued <= end:
            t(cur).invoiced += amount
            t(cur).invoiced_count += 1
        if _month_key(issued) in month_set:
            by_month.setdefault((_month_key(issued), cur), MonthAmount(month=_month_key(issued), currency=cur)).invoiced += amount

        if inv.status == "paid" and inv.paid_at is not None:
            paid_on = inv.paid_at.date()
            if start <= paid_on <= end:
                t(cur).collected += amount
                t(cur).collected_count += 1
                payments.append(
                    PaymentRow(
                        invoice_id=inv.id,
                        reference=inv.reference,
                        client_id=inv.client_id,
                        client_name=client_name,
                        paid_at=inv.paid_at,
                        amount=inv.amount,
                        currency=cur,
                        method=inv.payment_method,
                    )
                )
            if _month_key(paid_on) in month_set:
                by_month.setdefault((_month_key(paid_on), cur), MonthAmount(month=_month_key(paid_on), currency=cur)).collected += amount

        if inv.status in UNPAID:
            # Outstanding and aging describe today, whatever range is picked.
            t(cur).outstanding += amount
            t(cur).outstanding_count += 1
            bucket = aging.setdefault(cur, AgingBuckets(currency=cur))
            days = (today - inv.due_date).days if inv.due_date else None
            if days is None or days <= 0:
                bucket.not_due += amount
            else:
                t(cur).overdue += amount
                t(cur).overdue_count += 1
                if days <= 30:
                    bucket.days_0_30 += amount
                elif days <= 60:
                    bucket.days_31_60 += amount
                else:
                    bucket.days_60_plus += amount

    def cur_order(cur: str) -> tuple[int, str]:
        return (0 if cur == default_currency else 1, cur)

    payments.sort(key=lambda p: p.paid_at, reverse=True)
    month_rows = sorted(by_month.values(), key=lambda m: (m.month, cur_order(m.currency)))
    return FinanceSummary(
        start=start,
        end=end,
        default_currency=default_currency,
        totals=sorted(totals.values(), key=lambda x: cur_order(x.currency)),
        by_month=month_rows,
        aging=sorted(aging.values(), key=lambda x: cur_order(x.currency)),
        payments=payments,
    )

