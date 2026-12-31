from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select

from app.api.deps import DbSession
from app.api.utils import get_auth_claims
from app.models.client import Client
from app.models.coach import Coach
from app.schemas.auth_session import (
    AuthWhoamiClient,
    AuthWhoamiCoach,
    AuthWhoamiNone,
    ClientBootstrapRequest,
    ClientBootstrapResponse,
    CoachPublicPreview,
)
from app.schemas.coach import CoachBootstrapResponse
from app.services.client_invites import find_invited_client, redeem_invite
from app.services.invite_codes import ensure_coach_invite_code

router = APIRouter(prefix="/auth", tags=["auth"])


def _normalize_invite_code(raw: str | None) -> str | None:
    if raw is None:
        return None
    code = raw.strip().lower()
    return code or None


@router.get("/whoami")
async def whoami(
    db: DbSession,
    claims: dict = Depends(get_auth_claims),
):
    uid = claims["uid"]
    coach_result = await db.execute(select(Coach).where(Coach.auth_uid == uid))
    coach = coach_result.scalar_one_or_none()
    if coach:
        return AuthWhoamiCoach(id=coach.id, name=coach.name, email=coach.email)
    client_result = await db.execute(
        select(Client, Coach.name)
        .join(Coach, Client.coach_id == Coach.id)
        .where(Client.auth_uid == uid)
    )
    row = client_result.one_or_none()
    if row:
        client, coach_name = row
        return AuthWhoamiClient(
            id=client.id,
            name=client.name,
            email=client.email,
            coach_id=client.coach_id,
            coach_name=coach_name,
        )
    return AuthWhoamiNone()


@router.get("/coach-preview/{invite_code}", response_model=CoachPublicPreview)
async def coach_preview(invite_code: str, db: DbSession):
    code = _normalize_invite_code(invite_code)
    if not code:
        raise HTTPException(status_code=404, detail="Coach not found")
    result = await db.execute(select(Coach).where(func.lower(Coach.invite_code) == code))
    coach = result.scalar_one_or_none()
    if not coach:
        invited = await find_invited_client(db, code)
        if not invited:
            raise HTTPException(status_code=404, detail="Coach not found")
        coach = (await db.execute(select(Coach).where(Coach.id == invited.coach_id))).scalar_one()
        return CoachPublicPreview(name=coach.name, tagline=coach.tagline, invite_code=code, client_name=invited.name)
    return CoachPublicPreview(name=coach.name, tagline=coach.tagline, invite_code=coach.invite_code or code)


@router.post("/bootstrap", response_model=CoachBootstrapResponse)
async def bootstrap(
    db: DbSession,
    claims: dict = Depends(get_auth_claims),
):
    uid = claims["uid"]
    client_result = await db.execute(select(Client).where(Client.auth_uid == uid))
    if client_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is registered as a client. Use the client portal.",
        )
    result = await db.execute(select(Coach).where(Coach.auth_uid == uid))
    existing = result.scalar_one_or_none()
    if existing:
        await ensure_coach_invite_code(db, existing)
        await db.commit()
        await db.refresh(existing)
        return CoachBootstrapResponse(
            id=existing.id,
            email=existing.email,
            name=existing.name,
            auth_uid=existing.auth_uid,
            created=False,
        )
    coach = Coach(
        auth_uid=uid,
        email=claims.get("email") or "",
        name=claims.get("name") or claims.get("email") or "Coach",
    )
    db.add(coach)
    await db.flush()
    await ensure_coach_invite_code(db, coach)
    await db.commit()
    await db.refresh(coach)
    return CoachBootstrapResponse(
        id=coach.id,
        email=coach.email,
        name=coach.name,
        auth_uid=coach.auth_uid,
        created=True,
    )


@router.post("/client/bootstrap", response_model=ClientBootstrapResponse)
async def client_bootstrap(
    body: ClientBootstrapRequest,
    db: DbSession,
    claims: dict = Depends(get_auth_claims),
):
    uid = claims["uid"]
    email = (claims.get("email") or "").strip().lower() or None
    display_name = (body.name or claims.get("name") or claims.get("email") or "Client").strip()

    coach_result = await db.execute(select(Coach).where(Coach.auth_uid == uid))
    if coach_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is registered as a coach.",
        )

    invite_code = _normalize_invite_code(body.invite_code)
    invited = await find_invited_client(db, invite_code)

    existing_result = await db.execute(
        select(Client, Coach.name)
        .join(Coach, Client.coach_id == Coach.id)
        .where(Client.auth_uid == uid)
    )
    existing_row = existing_result.one_or_none()
    if existing_row:
        client, coach_name = existing_row
        if invited:
            # Don't drop them into the old profile as if the link had worked.
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This account is already connected to another client profile. "
                "Ask your coach to disconnect it from that profile, then open the link again.",
            )
        if email and client.auth_email != email:
            client.auth_email = email
            await db.commit()
        return ClientBootstrapResponse(
            id=client.id,
            coach_id=client.coach_id,
            name=client.name,
            email=client.email,
            auth_uid=client.auth_uid or uid,
            created=False,
            coach_name=coach_name,
        )

    if not invite_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invite_code is required for new client signup",
        )

    if invited:
        if not await redeem_invite(db, invited, invite_code, uid, email):
            raise HTTPException(status_code=404, detail="This invite link has already been used")
        coach = (await db.execute(select(Coach).where(Coach.id == invited.coach_id))).scalar_one()
        return ClientBootstrapResponse(
            id=invited.id,
            coach_id=invited.coach_id,
            name=invited.name,
            email=invited.email,
            auth_uid=uid,
            created=False,
            coach_name=coach.name,
        )

    coach_lookup = await db.execute(select(Coach).where(func.lower(Coach.invite_code) == invite_code))
    coach = coach_lookup.scalar_one_or_none()
    if not coach:
        raise HTTPException(status_code=404, detail="Invalid coach invite code")

    if email:
        link_result = await db.execute(
            select(Client)
            .where(
                Client.coach_id == coach.id,
                Client.auth_uid.is_(None),
                func.lower(Client.email) == email,
            )
            .limit(1)
        )
        linkable = link_result.scalar_one_or_none()
        if linkable:
            linkable.auth_uid = uid
            linkable.auth_email = email
            linkable.invite_code = None
            linkable.invite_expires_at = None
            if not linkable.name.strip():
                linkable.name = display_name
            await db.commit()
            await db.refresh(linkable)
            return ClientBootstrapResponse(
                id=linkable.id,
                coach_id=linkable.coach_id,
                name=linkable.name,
                email=linkable.email,
                auth_uid=uid,
                created=False,
                coach_name=coach.name,
            )

    client = Client(
        coach_id=coach.id,
        auth_uid=uid,
        auth_email=email,
        name=display_name,
        email=email,
        status="active",
        account_status="onboarding",
    )
    db.add(client)
    await db.commit()
    await db.refresh(client)
    return ClientBootstrapResponse(
        id=client.id,
        coach_id=client.coach_id,
        name=client.name,
        email=client.email,
        auth_uid=uid,
        created=True,
        coach_name=coach.name,
    )
