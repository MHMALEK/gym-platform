import hmac
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import verify_access_token
from app.models.client import Client
from app.models.coach import Coach
from app.models.coach_api_key import CoachApiKey
from app.services.coach_api_keys import hash_raw_key

DEV_CLIENT_TOKEN = "dev-client"


def _extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization[7:].strip()
    return token or None


async def _get_dev_coach(db: AsyncSession) -> Coach:
    result = await db.execute(select(Coach).where(Coach.auth_uid == settings.dev_coach_uid))
    coach = result.scalar_one_or_none()
    if not coach:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Coach profile not found. Call POST /auth/bootstrap first.",
        )
    return coach


async def _get_dev_client(db: AsyncSession) -> Client:
    result = await db.execute(select(Client).where(Client.auth_uid == settings.dev_client_uid))
    client = result.scalar_one_or_none()
    if not client:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Client profile not found. Call POST /auth/client/bootstrap first.",
        )
    return client


def _auth_headers_missing(x_api_key: str | None, authorization: str | None) -> bool:
    if x_api_key and x_api_key.strip():
        return False
    if not authorization or not authorization.strip():
        return True
    if not authorization.startswith("Bearer "):
        return True
    return not authorization[7:].strip()


def _is_dev_mcp_alias_key(raw: str | None) -> bool:
    if not settings.dev_bypass_auth or not raw or not raw.strip():
        return False
    aliases = {a.strip() for a in settings.dev_mcp_api_key_aliases.split(",") if a.strip()}
    return raw.strip() in aliases


def _is_dev_client_token(authorization: str | None) -> bool:
    return settings.dev_bypass_auth and _extract_bearer_token(authorization) == DEV_CLIENT_TOKEN


async def _coach_from_api_key_raw(db: AsyncSession, raw: str) -> Coach:
    raw = (raw or "").strip()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty API key",
        )
    h = hash_raw_key(raw)
    result = await db.execute(select(CoachApiKey).where(CoachApiKey.key_hash == h))
    key_row = result.scalar_one_or_none()
    if not key_row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )
    await db.execute(
        update(CoachApiKey)
        .where(CoachApiKey.id == key_row.id)
        .values(last_used_at=datetime.utcnow(), updated_at=datetime.utcnow())
    )
    cres = await db.execute(select(Coach).where(Coach.id == key_row.coach_id))
    coach = cres.scalar_one_or_none()
    if not coach:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Coach profile not found for API key",
        )
    return coach


async def _resolve_coach(
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    db: AsyncSession = Depends(get_db),
) -> Coach:
    if _is_dev_client_token(authorization):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Client accounts cannot access coach routes.",
        )

    if settings.dev_bypass_auth:
        if _is_dev_mcp_alias_key(x_api_key):
            return await _get_dev_coach(db)
        if _auth_headers_missing(x_api_key, authorization):
            return await _get_dev_coach(db)

    if x_api_key and x_api_key.strip():
        return await _coach_from_api_key_raw(db, x_api_key)

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header or X-API-Key",
        )
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Empty token")

    if token.startswith("gck_"):
        return await _coach_from_api_key_raw(db, token)

    try:
        claims = verify_access_token(token)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e)) from e

    uid = claims["uid"]
    client_result = await db.execute(select(Client).where(Client.auth_uid == uid))
    if client_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Client accounts cannot access coach routes.",
        )

    result = await db.execute(select(Coach).where(Coach.auth_uid == uid))
    coach = result.scalar_one_or_none()
    if not coach:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Coach profile not found. Call POST /auth/bootstrap first.",
        )
    return coach


async def get_current_client(
    authorization: Annotated[str | None, Header()] = None,
    db: AsyncSession = Depends(get_db),
) -> Client:
    if settings.dev_bypass_auth and _is_dev_client_token(authorization):
        return await _get_dev_client(db)

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Empty token")

    if settings.dev_bypass_auth and token == "dev":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Coach dev token cannot access client routes.",
        )

    try:
        claims = verify_access_token(token)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e)) from e

    uid = claims["uid"]
    coach_result = await db.execute(select(Coach).where(Coach.auth_uid == uid))
    if coach_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Coach accounts cannot access client routes.",
        )

    result = await db.execute(select(Client).where(Client.auth_uid == uid))
    client = result.scalar_one_or_none()
    if not client:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Client profile not found. Call POST /auth/client/bootstrap first.",
        )
    return client


COACH_ACTIVE = "active"
CLIENT_ACTIVE = "active"


def _forbidden(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail={"code": code, "message": message})


async def get_current_coach(coach: Annotated[Coach, Depends(_resolve_coach)]) -> Coach:
    if (coach.account_status or COACH_ACTIVE) != COACH_ACTIVE:
        raise _forbidden("coach_suspended", "This coach account is suspended. Contact support.")
    return coach


def client_access(client: Client, coach: Coach) -> str:
    """'active', or why the client cannot use the portal right now."""
    if (coach.account_status or COACH_ACTIVE) != COACH_ACTIVE:
        return "coach_inactive"
    if client.status != CLIENT_ACTIVE:
        return "client_inactive"
    return "active"


async def get_active_client(
    client: Annotated[Client, Depends(get_current_client)],
    db: AsyncSession = Depends(get_db),
) -> Client:
    coach = (await db.execute(select(Coach).where(Coach.id == client.coach_id))).scalar_one()
    access = client_access(client, coach)
    if access == "coach_inactive":
        raise _forbidden("coach_inactive", "Your coach's account is not active right now.")
    if access == "client_inactive":
        raise _forbidden("client_inactive", "Your coach has paused your access. Contact your coach to reactivate it.")
    return client


CurrentCoach = Annotated[Coach, Depends(get_current_coach)]
# Signed-in client, whatever their status (only for reading their own access state).
CurrentClient = Annotated[Client, Depends(get_current_client)]
# Signed-in client allowed to use the portal.
ActiveClient = Annotated[Client, Depends(get_active_client)]
DbSession = Annotated[AsyncSession, Depends(get_db)]


def _cron_authorized(x_billing_secret: str | None, authorization: str | None) -> bool:
    if settings.billing_cron_secret and x_billing_secret:
        if hmac.compare_digest(x_billing_secret, settings.billing_cron_secret):
            return True
    if settings.cron_secret and authorization:
        if hmac.compare_digest(authorization, f"Bearer {settings.cron_secret}"):
            return True
    return False


async def require_cron_secret(
    x_billing_secret: Annotated[str | None, Header(alias="X-Billing-Secret")] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    if not settings.billing_cron_secret and not settings.cron_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cron is not configured (set CRON_SECRET or BILLING_CRON_SECRET)",
        )
    if not _cron_authorized(x_billing_secret, authorization):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid cron secret")
