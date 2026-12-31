"""Push notifications to the mobile apps through Expo's push service.

Everything here runs after the caller has committed, in its own session, and never raises:
a message or a plan must be saved even when the notification cannot be sent.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import httpx
from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.client import Client
from app.models.client_device_token import ClientDeviceToken
from app.models.coach import Coach
from app.models.coach_device_token import CoachDeviceToken

logger = logging.getLogger(__name__)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push"
SEND_BATCH = 100  # Expo's limit per request
RECEIPT_BATCH = 1000
# The request that triggered the push waits for this call, so keep it short.
TIMEOUT_S = 4.0
MAX_DEVICES_PER_ACCOUNT = 10
PREVIEW_LEN = 140

DeviceToken = CoachDeviceToken | ClientDeviceToken
DeviceModel = type[CoachDeviceToken] | type[ClientDeviceToken]


@dataclass(frozen=True)
class Push:
    title: str
    body: str
    kind: str  # message | plan | invoice | test
    url: str  # screen to open in the app


NEW_TRAINING_PLAN = Push(
    title="New training plan", body="Your coach assigned you a new training plan.", kind="plan", url="/plans"
)
NEW_NUTRITION_PLAN = Push(
    title="New nutrition plan", body="Your coach assigned you a new nutrition plan.", kind="plan", url="/plans"
)


@dataclass
class PushResult:
    sent: int = 0
    errors: list[str] = field(default_factory=list)


def preview(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= PREVIEW_LEN else text[: PREVIEW_LEN - 1].rstrip() + "…"


# --- devices ---


def _owner(model: DeviceModel):
    return model.coach_id if model is CoachDeviceToken else model.client_id


async def register_device(
    db: AsyncSession, model: DeviceModel, owner_id: int, *, token: str, platform: str | None
) -> DeviceToken:
    owner = _owner(model)
    # The phone now belongs to whoever just signed in; the previous account must stop reaching it.
    await db.execute(delete(model).where(model.token == token, owner != owner_id))
    row = (await db.execute(select(model).where(model.token == token, owner == owner_id))).scalars().first()
    if row is None:
        row = model(token=token, **{owner.key: owner_id})
        db.add(row)
    row.platform = platform
    row.last_ticket_id = None
    row.updated_at = datetime.utcnow()
    await db.flush()
    stale = (
        await db.execute(
            select(model.id)
            .where(owner == owner_id)
            .order_by(model.updated_at.desc(), model.id.desc())
            .offset(MAX_DEVICES_PER_ACCOUNT)
        )
    ).scalars().all()
    if stale:
        await db.execute(delete(model).where(model.id.in_(stale)))
    await db.commit()
    await db.refresh(row)
    return row


async def unregister_device(db: AsyncSession, model: DeviceModel, owner_id: int, token: str) -> None:
    await db.execute(delete(model).where(model.token == token, _owner(model) == owner_id))
    await db.commit()


# --- Expo API ---


async def _post(path: str, payload: Any) -> Any:
    headers = {"Accept": "application/json"}
    if settings.expo_access_token:
        headers["Authorization"] = f"Bearer {settings.expo_access_token}"
    async with httpx.AsyncClient(timeout=TIMEOUT_S) as http:
        res = await http.post(f"{EXPO_PUSH_URL}/{path}", json=payload, headers=headers)
    if res.is_error:
        raise RuntimeError(f"Expo push HTTP {res.status_code}: {res.text[:300]}")
    return res.json()["data"]


def _error(reply: dict[str, Any]) -> tuple[str | None, str]:
    """(Expo error code, readable message) of a failed ticket or receipt."""
    return (reply.get("details") or {}).get("error"), str(reply.get("message") or "unknown error")


async def _send(db: AsyncSession, model: DeviceModel, outbox: Sequence[tuple[DeviceToken, Push]]) -> PushResult:
    result = PushResult()
    for i in range(0, len(outbox), SEND_BATCH):
        batch = outbox[i : i + SEND_BATCH]
        try:
            tickets = await _post(
                "send",
                [
                    {
                        "to": device.token,
                        "title": push.title,
                        "body": push.body,
                        "data": {"kind": push.kind, "url": push.url},
                        "sound": "default",
                        "channelId": "default",
                        "priority": "high",
                    }
                    for device, push in batch
                ],
            )
        except Exception as e:  # noqa: BLE001 - see module docstring
            logger.warning("Push batch failed: %s", e)
            result.errors.append(str(e))
            continue
        for (device, _), ticket in zip(batch, tickets):
            if ticket.get("status") == "ok":
                result.sent += 1
                await db.execute(
                    update(model).where(model.id == device.id).values(last_ticket_id=ticket.get("id"))
                )
                continue
            code, message = _error(ticket)
            result.errors.append(message)
            if code == "DeviceNotRegistered":
                await db.execute(delete(model).where(model.id == device.id))
            else:
                logger.warning("Push rejected (%s): %s", code, message)
        await db.commit()
    return result


# --- recipients ---

_COACH_ACTIVE = or_(Coach.account_status.is_(None), Coach.account_status == "active")


async def client_devices(db: AsyncSession, client_ids: Sequence[int]) -> list[ClientDeviceToken]:
    """Phones of these clients, leaving out anyone who cannot use the portal right now."""
    rows = await db.execute(
        select(ClientDeviceToken)
        .join(Client, Client.id == ClientDeviceToken.client_id)
        .join(Coach, Coach.id == Client.coach_id)
        .where(ClientDeviceToken.client_id.in_(client_ids), Client.status == "active", _COACH_ACTIVE)
    )
    return list(rows.scalars())


async def notify_clients(client_ids: Sequence[int], push: Push) -> PushResult:
    try:
        async with AsyncSessionLocal() as db:
            devices = await client_devices(db, client_ids)
            return await _send(db, ClientDeviceToken, [(d, push) for d in devices])
    except Exception as e:  # noqa: BLE001 - see module docstring
        logger.exception("Could not notify clients")
        return PushResult(errors=[str(e)])


async def notify_coach(coach_id: int, push: Push) -> PushResult:
    try:
        async with AsyncSessionLocal() as db:
            rows = await db.execute(
                select(CoachDeviceToken)
                .join(Coach, Coach.id == CoachDeviceToken.coach_id)
                .where(Coach.id == coach_id, _COACH_ACTIVE)
            )
            return await _send(db, CoachDeviceToken, [(d, push) for d in rows.scalars()])
    except Exception as e:  # noqa: BLE001 - see module docstring
        logger.exception("Could not notify coach")
        return PushResult(errors=[str(e)])


async def send_to_client_devices(db: AsyncSession, outbox: Sequence[tuple[ClientDeviceToken, Push]]) -> PushResult:
    return await _send(db, ClientDeviceToken, outbox)


# --- receipts ---


async def drop_dead_devices(db: AsyncSession) -> int:
    """Read the delivery receipt of each phone's last push and forget phones that uninstalled the app.

    Expo keeps receipts for a day, so one daily run is enough. A receipt that is already gone is
    skipped; the next push to that phone gets a new one.
    """
    dropped = 0
    for model in (CoachDeviceToken, ClientDeviceToken):
        pending = (
            await db.execute(select(model.id, model.last_ticket_id).where(model.last_ticket_id.isnot(None)))
        ).all()
        for i in range(0, len(pending), RECEIPT_BATCH):
            batch = pending[i : i + RECEIPT_BATCH]
            try:
                receipts = await _post("getReceipts", {"ids": [ticket for _, ticket in batch]})
            except Exception as e:  # noqa: BLE001 - see module docstring
                logger.warning("Could not read push receipts: %s", e)
                continue
            for device_id, ticket in batch:
                receipt = receipts.get(ticket) or {}
                # Only if the phone has not registered again or been sent something newer meanwhile.
                same = (model.id == device_id, model.last_ticket_id == ticket)
                code, message = _error(receipt) if receipt.get("status") == "error" else (None, "")
                if code == "DeviceNotRegistered":
                    await db.execute(delete(model).where(*same))
                    dropped += 1
                    continue
                if message:
                    logger.warning("Push not delivered (%s): %s", code, message)
                await db.execute(update(model).where(*same).values(last_ticket_id=None))
            await db.commit()
    return dropped
