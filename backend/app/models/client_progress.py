from datetime import date
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class ClientProgressEntry(Base, TimestampMixin):
    """A client's own body measurements on one date. Every measurement is optional, but one is required."""

    __tablename__ = "client_progress_entries"
    __table_args__ = (Index("ix_client_progress_entries_client_date", "client_id", "recorded_on"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    recorded_on: Mapped[date] = mapped_column(Date, nullable=False)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    body_fat_pct: Mapped[Decimal | None] = mapped_column(Numeric(4, 1), nullable=True)
    chest_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1), nullable=True)
    waist_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1), nullable=True)
    hips_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1), nullable=True)
    arm_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1), nullable=True)
    thigh_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    client = relationship("Client", back_populates="progress_entries")


class ClientProgressPhoto(Base, TimestampMixin):
    """A private body photo. Never a MediaAsset: those have public URLs (see services/private_photos.py)."""

    __tablename__ = "client_progress_photos"
    __table_args__ = (Index("ix_client_progress_photos_client_date", "client_id", "taken_on"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    taken_on: Mapped[date] = mapped_column(Date, nullable=False)
    pose: Mapped[str] = mapped_column(String(16), nullable=False, default="front")
    storage_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(255), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)

    client = relationship("Client", back_populates="progress_photos")
