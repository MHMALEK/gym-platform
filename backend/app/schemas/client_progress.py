from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

from app.schemas.common import ORMBase

MEASUREMENT_FIELDS = ("weight_kg", "body_fat_pct", "chest_cm", "waist_cm", "hips_cm", "arm_cm", "thigh_cm")

PhotoPose = Literal["front", "side", "back", "other"]


def not_in_future(v: date) -> date:
    # The server runs on UTC; a client east of it may already be on the next day.
    if v > datetime.utcnow().date() + timedelta(days=1):
        raise ValueError("Date cannot be in the future")
    if v.year < 1950:
        raise ValueError("Date is too far in the past")
    return v


PastDate = Annotated[date, AfterValidator(not_in_future)]
Weight = Annotated[float, Field(ge=20, le=500)]
BodyFat = Annotated[float, Field(ge=1, le=80)]
Girth = Annotated[float, Field(ge=10, le=300)]


class _Measurements(BaseModel):
    weight_kg: Weight | None = None
    body_fat_pct: BodyFat | None = None
    chest_cm: Girth | None = None
    waist_cm: Girth | None = None
    hips_cm: Girth | None = None
    arm_cm: Girth | None = None
    thigh_cm: Girth | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("notes")
    @classmethod
    def blank_notes_to_none(cls, v: str | None) -> str | None:
        return (v or "").strip() or None


class ProgressEntryCreate(_Measurements):
    recorded_on: PastDate

    @model_validator(mode="after")
    def needs_a_measurement(self):
        if all(getattr(self, f) is None for f in MEASUREMENT_FIELDS):
            raise ValueError("Enter at least one measurement")
        return self


class ProgressEntryUpdate(_Measurements):
    """Only the fields sent are changed; null clears a measurement."""

    recorded_on: PastDate | None = None


class ProgressEntryRead(ORMBase):
    id: int
    recorded_on: date
    weight_kg: float | None
    body_fat_pct: float | None
    chest_cm: float | None
    waist_cm: float | None
    hips_cm: float | None
    arm_cm: float | None
    thigh_cm: float | None
    notes: str | None


class ProgressPhotoRead(ORMBase):
    """Metadata only. The image needs an authenticated request to .../photos/{id}/image."""

    id: int
    taken_on: date
    pose: str


class ClientProgressRead(BaseModel):
    # Newest first.
    entries: list[ProgressEntryRead]
    photos: list[ProgressPhotoRead]
    # False on the shared public demo, where every visitor is the same client.
    photos_enabled: bool
