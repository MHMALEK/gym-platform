"""Personal invites: a link that connects whoever signs up through it to one existing client.

The link opens a record with private data, so it is long and random, works
once, expires, and a new one replaces the old one.
"""

from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.client import Client
from app.models.client_device_token import ClientDeviceToken
from app.services.invite_codes import generate_invite_code

# Coach codes are 8 characters; these are guess-proof (about 124 bits) and never collide with them.
PERSONAL_CODE_LENGTH = 24
INVITE_LIFETIME = timedelta(days=14)


def _open_invite(code: str):
    return (
        Client.invite_code == code,
        Client.auth_uid.is_(None),
        Client.invite_expires_at > datetime.utcnow(),
    )


async def find_invited_client(db: AsyncSession, code: str | None) -> Client | None:
    if not code or len(code) != PERSONAL_CODE_LENGTH:
        return None
    return (await db.execute(select(Client).where(*_open_invite(code)))).scalar_one_or_none()


async def redeem_invite(db: AsyncSession, client: Client, code: str, uid: str, email: str | None) -> bool:
    """Connect the account. One conditional UPDATE, so two people opening the link can't both get in."""
    result = await db.execute(
        update(Client)
        .where(Client.id == client.id, *_open_invite(code))
        .values(auth_uid=uid, auth_email=email, invite_code=None, invite_expires_at=None)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    await db.refresh(client)
    return result.rowcount == 1


async def issue_invite(db: AsyncSession, client: Client, *, renew: bool) -> None:
    """Keep the current link while it works, so copying it twice doesn't break the first copy."""
    if client.auth_uid:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This client is already connected to an account.")
    now = datetime.utcnow()
    usable = client.invite_code and client.invite_expires_at and client.invite_expires_at > now
    if usable and not renew:
        return
    client.invite_code = generate_invite_code(PERSONAL_CODE_LENGTH)
    client.invite_expires_at = now + INVITE_LIFETIME
    await db.commit()


async def disconnect_account(db: AsyncSession, client: Client) -> None:
    """The account loses access at once; everything in the client's record stays."""
    client.auth_uid = None
    client.auth_email = None
    client.invite_code = None
    client.invite_expires_at = None
    await db.execute(delete(ClientDeviceToken).where(ClientDeviceToken.client_id == client.id))
    await db.commit()
