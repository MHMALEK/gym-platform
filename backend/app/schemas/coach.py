import re

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMBase
from app.schemas.dashboard import DashboardSummary

_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


class CoachRead(ORMBase):
    id: int
    email: str
    name: str
    auth_uid: str
    invite_code: str | None = None
    tagline: str | None = None
    primary_color: str | None = None
    logo_media_asset_id: int | None = None
    logo_url: str | None = None
    payment_instructions: str | None = None
    default_currency: str = "USD"
    # Currencies clients can pay online in; "*" means any currency not listed. Empty: not set up.
    online_payment_currencies: list[str] = []
    insights: DashboardSummary | None = None


class CoachUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    tagline: str | None = Field(None, max_length=500)
    primary_color: str | None = Field(None, max_length=16)
    logo_media_asset_id: int | None = None
    payment_instructions: str | None = Field(None, max_length=4000)
    default_currency: str | None = Field(None, min_length=3, max_length=8)

    @field_validator("payment_instructions", mode="before")
    @classmethod
    def blank_instructions_to_none(cls, v: str | None) -> str | None:
        if isinstance(v, str) and not v.strip():
            return None
        return v.strip() if isinstance(v, str) else v

    @field_validator("default_currency", mode="before")
    @classmethod
    def normalize_currency(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = str(v).strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", s):
            raise ValueError("default_currency must be a 3-letter currency code")
        return s

    @field_validator("tagline", mode="before")
    @classmethod
    def empty_tagline_to_none(cls, v: str | None) -> str | None:
        if v is not None and isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator("primary_color", mode="before")
    @classmethod
    def normalize_color(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not s:
            return None
        if not _HEX_COLOR.match(s):
            raise ValueError("primary_color must be a #RRGGBB hex color")
        return s


class CoachBootstrapResponse(ORMBase):
    id: int
    email: str
    name: str
    auth_uid: str
    created: bool


class DeviceTokenCreate(BaseModel):
    # One malformed token makes Expo reject the whole batch, so refuse it here.
    token: str = Field(max_length=512, pattern=r"^Expo(nent)?PushToken\[[^\[\]\s]+\]$")
    platform: str | None = Field(None, max_length=64)


class DeviceTokenRead(ORMBase):
    id: int
    token: str
    platform: str | None
