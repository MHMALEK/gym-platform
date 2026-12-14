from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class TrainingPlan(Base, TimestampMixin):
    __tablename__ = "training_plans"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    coach_id: Mapped[int | None] = mapped_column(
        ForeignKey("coaches.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    workout_rich_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_catalog_plan_id: Mapped[int | None] = mapped_column(nullable=True)
    venue_type: Mapped[str] = mapped_column(String(32), nullable=False, default="mixed", server_default="mixed")
    # JSON list of {"title", "notes"}; items point into it with day_index.
    days_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Stable key for platform starter programs (coach_id is NULL); see app/data/programs.json.
    catalog_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    coach = relationship("Coach", back_populates="training_plans", foreign_keys=[coach_id])
    items = relationship(
        "TrainingPlanItem",
        back_populates="training_plan",
        cascade="all, delete-orphan",
        order_by="TrainingPlanItem.sort_order",
    )

    @property
    def days(self):
        from app.schemas.workout_days import complete_days, parse_days_json

        return complete_days(parse_days_json(self.days_json), (it.day_index for it in self.__dict__.get("items", []) or []))
