from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class ClientDeviceToken(Base, TimestampMixin):
    """A phone signed in to the client app (Expo push token)."""

    __tablename__ = "client_device_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    platform: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Expo ticket of the last push, until the daily run has read its delivery receipt.
    last_ticket_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
