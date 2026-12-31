from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMBase

InvoiceStatus = Literal["pending", "paid", "overdue", "cancelled"]
PaymentMethod = Literal["cash", "bank_transfer", "card_in_person", "other"]


class ClientSummary(BaseModel):
    id: int
    name: str


class InvoiceCreate(BaseModel):
    client_id: int
    reference: str | None = None
    amount: Decimal | None = None
    # Defaults to the coach's currency when omitted.
    currency: str | None = None
    due_date: date | None = None
    status: InvoiceStatus = "pending"
    notes: str | None = None
    internal_notes: str | None = None
    subscription_id: int | None = None
    invoice_period_start: date | None = None
    invoice_period_end: date | None = None


class RecordPayment(BaseModel):
    """A payment the coach received outside the app."""

    paid_on: date | None = None  # defaults to today
    method: PaymentMethod
    reference: str | None = Field(default=None, max_length=128)
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("reference", "note", mode="before")
    @classmethod
    def blank_to_none(cls, v: str | None) -> str | None:
        if isinstance(v, str) and not v.strip():
            return None
        return v.strip() if isinstance(v, str) else v


class InvoiceFromSubscriptionCreate(BaseModel):
    subscription_id: int


class InvoiceUpdate(BaseModel):
    reference: str | None = None
    amount: Decimal | None = None
    currency: str | None = None
    due_date: date | None = None
    status: InvoiceStatus | None = None
    notes: str | None = None
    internal_notes: str | None = None
    paid_at: datetime | None = None
    payment_provider: str | None = None
    external_payment_id: str | None = None
    payment_method: PaymentMethod | None = None
    payment_reference: str | None = Field(default=None, max_length=128)
    payment_note: str | None = None

    @field_validator("reference", "notes", "payment_reference", "payment_note", "internal_notes", "payment_provider", "external_payment_id", mode="before")
    @classmethod
    def empty_to_none(cls, v: str | None) -> str | None:
        if v == "":
            return None
        return v


class InvoiceRead(ORMBase):
    id: int
    client_id: int
    subscription_id: int | None
    reference: str | None
    amount: Decimal | None
    currency: str
    due_date: date | None
    invoice_period_start: date | None
    invoice_period_end: date | None
    status: str
    notes: str | None
    internal_notes: str | None
    paid_at: datetime | None
    payment_provider: str | None
    external_payment_id: str | None
    payment_method: str | None = None
    payment_reference: str | None = None
    payment_note: str | None = None
    created_at: datetime
    updated_at: datetime
    client: ClientSummary | None = None


class StartPaymentResponse(BaseModel):
    # "redirect": send the payer to checkout_url. "processing": already paid, the bank is still
    # settling it. "paid": nothing left to pay.
    status: Literal["redirect", "processing", "paid"]
    checkout_url: str | None = None
    invoice_id: int
