"""Training days of a program ("Day 1 – Push", …), stored as JSON next to the items."""

import json
from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_DAYS = 14


class PlanDay(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = Field(default="", max_length=120)
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, v: str) -> str:
        return (v or "").strip()

    @field_validator("notes")
    @classmethod
    def _strip_notes(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        return s or None


def parse_days_json(raw: str | None) -> list[PlanDay]:
    if not raw or not raw.strip():
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    out: list[PlanDay] = []
    for row in data[:MAX_DAYS]:
        if isinstance(row, dict):
            try:
                out.append(PlanDay.model_validate(row))
            except ValueError:
                out.append(PlanDay())
    return out


def complete_days(days: list[PlanDay], day_indexes: Iterable[int]) -> list[PlanDay]:
    """Pad to cover every day an item points at. Untitled days stay empty; clients render "Day N" in their language."""
    needed = max([len(days), *[i + 1 for i in day_indexes]], default=0)
    needed = max(needed, 1)
    padded = list(days) + [PlanDay() for _ in range(needed - len(days))]
    return padded


def days_to_json(days: list[PlanDay] | None) -> str | None:
    if not days:
        return None
    return json.dumps([d.model_dump() for d in days[:MAX_DAYS]])
