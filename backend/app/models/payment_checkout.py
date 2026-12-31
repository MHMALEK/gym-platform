from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class PaymentCheckout(Base, TimestampMixin):
    """One attempt to pay an invoice online. Kept after the invoice is deleted: it records real money."""

    __tablename__ = "payment_checkouts"
    __table_args__ = (UniqueConstraint("provider", "external_id", name="uq_payment_checkouts_provider_external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    invoice_id: Mapped[int | None] = mapped_column(
        ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    # Stripe Checkout Session id, or ZarinPal authority.
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    checkout_url: Mapped[str] = mapped_column(Text, nullable=False)
    # The invoice's amount and currency when the checkout was created.
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    # open | processing (paid by a slow method, not settled yet) | paid | closed
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    # Stripe PaymentIntent id, or ZarinPal ref_id.
    payment_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
