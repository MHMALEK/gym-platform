"""Client progress: body measurements over time and private photos."""

import logging
from datetime import date

from fastapi import HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.client import Client
from app.models.client_progress import ClientProgressEntry, ClientProgressPhoto
from app.schemas.client_progress import (
    MEASUREMENT_FIELDS,
    ClientProgressRead,
    ProgressEntryCreate,
    ProgressEntryRead,
    ProgressEntryUpdate,
    ProgressPhotoRead,
)
from app.services import private_photos
from app.services.supabase_storage import StorageError

log = logging.getLogger(__name__)

MAX_ENTRIES = 1000
MAX_PHOTOS_PER_CLIENT = 200


def photos_enabled() -> bool:
    # On the public demo everyone is signed in as the same client, so nothing there is private.
    return not settings.demo_auto_seed


async def read_progress(db: AsyncSession, client_id: int) -> ClientProgressRead:
    entries = await db.scalars(
        select(ClientProgressEntry)
        .where(ClientProgressEntry.client_id == client_id)
        .order_by(ClientProgressEntry.recorded_on.desc(), ClientProgressEntry.id.desc())
        .limit(MAX_ENTRIES)
    )
    photos = await db.scalars(
        select(ClientProgressPhoto)
        .where(ClientProgressPhoto.client_id == client_id)
        .order_by(ClientProgressPhoto.taken_on.desc(), ClientProgressPhoto.id.desc())
    )
    return ClientProgressRead(
        entries=[ProgressEntryRead.model_validate(e) for e in entries],
        photos=[ProgressPhotoRead.model_validate(p) for p in photos],
        photos_enabled=photos_enabled(),
    )


async def _sync_profile_weight(db: AsyncSession, client: Client) -> None:
    """Keep the weight on the client's profile equal to their newest logged weight."""
    await db.flush()
    latest = await db.scalar(
        select(ClientProgressEntry.weight_kg)
        .where(ClientProgressEntry.client_id == client.id, ClientProgressEntry.weight_kg.is_not(None))
        .order_by(ClientProgressEntry.recorded_on.desc(), ClientProgressEntry.id.desc())
        .limit(1)
    )
    if latest is not None:
        client.weight_kg = latest


async def _get_entry(db: AsyncSession, client_id: int, entry_id: int) -> ClientProgressEntry:
    row = await db.scalar(
        select(ClientProgressEntry).where(
            ClientProgressEntry.id == entry_id, ClientProgressEntry.client_id == client_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Entry not found")
    return row


async def create_entry(db: AsyncSession, client: Client, body: ProgressEntryCreate) -> ProgressEntryRead:
    row = ClientProgressEntry(client_id=client.id, **body.model_dump())
    db.add(row)
    await _sync_profile_weight(db, client)
    await db.commit()
    await db.refresh(row)
    return ProgressEntryRead.model_validate(row)


async def update_entry(
    db: AsyncSession, client: Client, entry_id: int, body: ProgressEntryUpdate
) -> ProgressEntryRead:
    row = await _get_entry(db, client.id, entry_id)
    data = body.model_dump(exclude_unset=True)
    if data.get("recorded_on", row.recorded_on) is None:
        del data["recorded_on"]
    for k, v in data.items():
        setattr(row, k, v)
    if all(getattr(row, f) is None for f in MEASUREMENT_FIELDS):
        raise HTTPException(status_code=422, detail="Enter at least one measurement")
    await _sync_profile_weight(db, client)
    await db.commit()
    await db.refresh(row)
    return ProgressEntryRead.model_validate(row)


async def delete_entry(db: AsyncSession, client: Client, entry_id: int) -> None:
    row = await _get_entry(db, client.id, entry_id)
    await db.delete(row)
    await _sync_profile_weight(db, client)
    await db.commit()


async def _get_photo(db: AsyncSession, client_id: int, photo_id: int) -> ClientProgressPhoto:
    row = await db.scalar(
        select(ClientProgressPhoto).where(
            ClientProgressPhoto.id == photo_id, ClientProgressPhoto.client_id == client_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    return row


async def add_photo(db: AsyncSession, client: Client, data: bytes, taken_on: date, pose: str) -> ProgressPhotoRead:
    if not photos_enabled():
        raise HTTPException(status_code=409, detail="Photos are turned off in the shared demo")
    if len(data) > private_photos.MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Photo is too large")
    count = await db.scalar(
        select(func.count()).select_from(ClientProgressPhoto).where(ClientProgressPhoto.client_id == client.id)
    )
    if (count or 0) >= MAX_PHOTOS_PER_CLIENT:
        raise HTTPException(status_code=409, detail="Photo limit reached; delete older photos first")
    try:
        jpeg = await private_photos.reencode_photo(data)
    except private_photos.InvalidPhoto as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    try:
        provider, path = await private_photos.store(client.id, jpeg)
    except StorageError as e:
        log.warning("Could not store progress photo", exc_info=True)
        raise HTTPException(status_code=502, detail="Storage is unavailable, try again") from e
    row = ClientProgressPhoto(
        client_id=client.id,
        taken_on=taken_on,
        pose=pose,
        storage_provider=provider,
        storage_path=path,
        byte_size=len(jpeg),
    )
    db.add(row)
    try:
        await db.commit()
    except Exception:
        await private_photos.remove(provider, path)
        raise
    await db.refresh(row)
    return ProgressPhotoRead.model_validate(row)


async def photo_response(db: AsyncSession, client_id: int, photo_id: int) -> Response:
    """The image itself. Callers must already have checked access to ``client_id``."""
    row = await _get_photo(db, client_id, photo_id)
    try:
        data = await private_photos.load(row.storage_provider, row.storage_path)
    except StorageError as e:
        log.warning("Could not load progress photo %s", photo_id, exc_info=True)
        raise HTTPException(status_code=502, detail="Storage is unavailable, try again") from e
    if data is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    return Response(
        content=data,
        media_type=private_photos.CONTENT_TYPE,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


async def _remove_file(photo: ClientProgressPhoto) -> None:
    try:
        await private_photos.remove(photo.storage_provider, photo.storage_path)
    except StorageError as e:
        # Never report a body photo as deleted while the file may still exist.
        log.warning("Could not delete progress photo %s", photo.id, exc_info=True)
        raise HTTPException(status_code=502, detail="Could not delete the photo, try again") from e


async def delete_photo(db: AsyncSession, client_id: int, photo_id: int) -> None:
    row = await _get_photo(db, client_id, photo_id)
    await _remove_file(row)
    await db.delete(row)
    await db.commit()


async def delete_all_photos(db: AsyncSession, client_ids: list[int]) -> None:
    """Remove files before their clients are deleted: the rows cascade in the database, the files do not."""
    if not client_ids:
        return
    rows = await db.scalars(select(ClientProgressPhoto).where(ClientProgressPhoto.client_id.in_(client_ids)))
    for row in rows.all():
        await _remove_file(row)
        await db.delete(row)
    await db.flush()
