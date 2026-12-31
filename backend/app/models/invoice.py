from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Index, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Invoice(Base, TimestampMixin):
    __tablename__ = "invoices"
    __table_args__ = (
        # One invoice per subscription period (renewal runs rely on it).
        Index(
            "ix_invoices_subscription_period",
            "subscription_id",
            "invoice_period_start",
            "invoice_period_end",
            unique=True,
            sqlite_where=text("subscription_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), index=True)
    subscription_id: Mapped[int | None] = mapped_column(
        ForeignKey("client_subscriptions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD", nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    invoice_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    invoice_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    internal_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payment_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Recorded by hand: cash, bank_transfer, card_in_person, other. Set by the app: online.
    payment_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payment_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payment_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_payment_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Last push reminder sent, as "<stage>:<due date>" (services/invoice_reminders.py).
    reminder_mark: Mapped[str | None] = mapped_column(String(32), nullable=True)

    client = relationship("Client", back_populates="invoices")
    subscription = relationship("ClientSubscription", back_populates="invoices")
