from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.client import ClientCoachingPlanRead
from app.schemas.common import ORMBase


class CoachPublicPreview(BaseModel):
    name: str
    tagline: str | None = None
    invite_code: str
    # Set for a personal invite: whose record it opens.
    client_name: str | None = None


class ClientBootstrapRequest(BaseModel):
    invite_code: str | None = Field(
        default=None,
        max_length=32,
        description="Required on first signup: the coach's general code, or a client's personal one.",
    )
    name: str | None = Field(default=None, max_length=255)


class ClientBootstrapResponse(ORMBase):
    id: int
    coach_id: int
    name: str
    email: str | None
    auth_uid: str
    created: bool
    coach_name: str


class AuthWhoamiCoach(BaseModel):
    role: Literal["coach"] = "coach"
    id: int
    name: str
    email: str


class AuthWhoamiClient(BaseModel):
    role: Literal["client"] = "client"
    id: int
    name: str
    email: str | None
    coach_id: int
    coach_name: str


class AuthWhoamiNone(BaseModel):
    role: None = None


AuthWhoamiResponse = AuthWhoamiCoach | AuthWhoamiClient | AuthWhoamiNone


class ClientMeRead(BaseModel):
    id: int
    name: str
    email: str | None
    coach_id: int
    coach_name: str
    coach_tagline: str | None = None
    # How to pay the coach directly; shown on unpaid invoices.
    coach_payment_instructions: str | None = None
    status: str
    account_status: str
    # The client's own profile; editable through PATCH /client/me (weight comes from the progress log).
    phone: str | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    goal: str | None = None
    # "active", "client_inactive" (coach paused this client) or "coach_inactive" (coach suspended)
    access: str = "active"
    # Withheld unless access is "active".
    coaching_plan: ClientCoachingPlanRead | None = None


class ClientMeUpdate(BaseModel):
    """What clients may change about themselves. Email is their sign-in identity, so it is not here."""

    name: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    height_cm: float | None = Field(default=None, ge=50, le=260)
    goal: str | None = Field(default=None, max_length=500)

    @field_validator("name", "phone", "goal")
    @classmethod
    def blank_to_none(cls, v: str | None) -> str | None:
        return (v or "").strip() or None


class ClientPortalInvoiceRead(BaseModel):
    id: int
    reference: str | None
    amount: Decimal | None
    currency: str
    due_date: date | None
    invoice_period_start: date | None
    invoice_period_end: date | None
    status: str
    notes: str | None
    paid_at: datetime | None
    payment_method: str | None = None
    can_pay_online: bool = False
    # Single-invoice reads only: "open" (a checkout was started) or "processing" (bank still settling).
    online_payment: str | None = None
    created_at: datetime
    updated_at: datetime
