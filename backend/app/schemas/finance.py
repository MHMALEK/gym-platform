from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class CurrencyTotals(BaseModel):
    currency: str
    invoiced: Decimal = Decimal(0)
    invoiced_count: int = 0
    collected: Decimal = Decimal(0)
    collected_count: int = 0
    outstanding: Decimal = Decimal(0)
    outstanding_count: int = 0
    overdue: Decimal = Decimal(0)
    overdue_count: int = 0


class MonthAmount(BaseModel):
    month: str  # YYYY-MM
    currency: str
    invoiced: Decimal = Decimal(0)
    collected: Decimal = Decimal(0)


class AgingBuckets(BaseModel):
    """Unpaid amounts by days past due."""

    currency: str
    not_due: Decimal = Decimal(0)
    days_0_30: Decimal = Decimal(0)
    days_31_60: Decimal = Decimal(0)
    days_60_plus: Decimal = Decimal(0)


class PaymentRow(BaseModel):
    invoice_id: int
    reference: str | None
    client_id: int
    client_name: str
    paid_at: datetime
    amount: Decimal | None
    currency: str
    method: str | None


class FinanceSummary(BaseModel):
    start: date
    end: date
    default_currency: str
    totals: list[CurrencyTotals]
    by_month: list[MonthAmount]
    aging: list[AgingBuckets]
    payments: list[PaymentRow]
