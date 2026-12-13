import mimetypes
import re

import uuid

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.api.deps import CurrentCoach, DbSession
from app.core.config import settings
from sqlalchemy import select

from app.core.media_util import (
    absolute_upload_path,
    asset_public_url,
    build_storage_rel_path,
    content_type_allowed,
    extension_for_type,
    safe_filename_stem,
)
from app.models.media_asset import MediaAsset
from app.schemas.media import (
    MediaAssetRead,
    MediaRegister,
    MediaStorageConfig,
    MediaUploadComplete,
    MediaUploadUrlRequest,
    MediaUploadUrlResponse,
    is_safe_public_url,
)
from app.services import supabase_storage

router = APIRouter(prefix="/media", tags=["media"])


def serialize_media_asset(a: MediaAsset) -> MediaAssetRead:
    return MediaAssetRead(
        id=a.id,
        coach_id=a.coach_id,
        storage_provider=a.storage_provider,
        storage_path=a.storage_path,
        content_type=a.content_type,
        byte_size=a.byte_size,
        original_filename=a.original_filename,
        public_url=asset_public_url(a.storage_provider, a.storage_path),
    )


_OBJECT_NAME = re.compile(r"^[0-9a-f]{32}\.[a-z0-9]{2,5}$")


def _require_storage() -> None:
    if not settings.supabase_storage_enabled:
        raise HTTPException(status_code=409, detail="Direct upload is not configured; use /media/upload")


@router.get("/config", response_model=MediaStorageConfig)
async def media_config(coach: CurrentCoach):
    return MediaStorageConfig(
        direct_upload=settings.supabase_storage_enabled,
        max_bytes=settings.media_max_upload_bytes,
    )


@router.post("/upload-url", response_model=MediaUploadUrlResponse)
async def create_upload_url(body: MediaUploadUrlRequest, coach: CurrentCoach):
    """Signed URL the browser uploads to directly. The path is chosen here, inside the coach's folder."""
    _require_storage()
    ct = body.content_type.split(";")[0].strip().lower()
    if not content_type_allowed(ct):
        raise HTTPException(status_code=400, detail="Unsupported file type")
    if body.byte_size > settings.media_max_upload_bytes:
        raise HTTPException(status_code=413, detail="File too large")
    path = f"{supabase_storage.coach_prefix(coach.id)}{uuid.uuid4().hex}{extension_for_type(ct)}"
    try:
        upload_url, token = await supabase_storage.create_signed_upload(path)
    except supabase_storage.StorageError as e:
        raise HTTPException(status_code=502, detail="Storage is unavailable, try again") from e
    return MediaUploadUrlResponse(upload_url=upload_url, token=token, path=path)


@router.post("/complete", response_model=MediaAssetRead, status_code=201)
async def complete_upload(body: MediaUploadComplete, coach: CurrentCoach, db: DbSession):
    """Register an object the browser uploaded with a signed URL. Size and type come from Storage, not the client."""
    _require_storage()
    prefix = supabase_storage.coach_prefix(coach.id)
    name = body.path[len(prefix):] if body.path.startswith(prefix) else ""
    if not _OBJECT_NAME.match(name):
        raise HTTPException(status_code=403, detail="Not your upload")

    existing = await db.scalar(
        select(MediaAsset).where(MediaAsset.storage_provider == "supabase", MediaAsset.storage_path == body.path)
    )
    if existing:
        return serialize_media_asset(existing)

    try:
        info = await supabase_storage.object_info(body.path)
    except supabase_storage.StorageError as e:
        raise HTTPException(status_code=502, detail="Storage is unavailable, try again") from e
    if info is None:
        raise HTTPException(status_code=404, detail="Upload not found")
    if not content_type_allowed(info.content_type) or info.size > settings.media_max_upload_bytes:
        try:
            await supabase_storage.delete_object(body.path)
        except supabase_storage.StorageError:
            pass
        raise HTTPException(status_code=400, detail="Unsupported or oversized file")

    asset = MediaAsset(
        coach_id=coach.id,
        storage_provider="supabase",
        storage_path=body.path,
        content_type=info.content_type,
        byte_size=info.size,
        original_filename=safe_filename_stem(body.original_filename),
    )
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    return serialize_media_asset(asset)


@router.post("/upload", response_model=MediaAssetRead, status_code=201)
async def upload_media(
    coach: CurrentCoach,
    db: DbSession,
    file: UploadFile = File(...),
):
    """Store on the API server's disk. Local development only."""
    if settings.is_production:
        raise HTTPException(status_code=409, detail="Use direct upload (/media/upload-url) in production")
    raw_ct = (file.content_type or "").split(";")[0].strip().lower()
    if not content_type_allowed(raw_ct):
        guessed, _ = mimetypes.guess_type(file.filename or "")
        g = (guessed or "").lower()
        if content_type_allowed(g):
            raw_ct = g
        else:
            raise HTTPException(status_code=400, detail="Unsupported file type")

    rel_path = build_storage_rel_path(coach.id, raw_ct)
    dest = absolute_upload_path(rel_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    size = 0
    try:
        with dest.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > settings.media_max_upload_bytes:
                    dest.unlink(missing_ok=True)
                    raise HTTPException(status_code=413, detail="File too large")
                out.write(chunk)
    finally:
        await file.close()

    asset = MediaAsset(
        coach_id=coach.id,
        storage_provider="local",
        storage_path=rel_path,
        content_type=raw_ct,
        byte_size=size,
        original_filename=safe_filename_stem(file.filename),
    )
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    return serialize_media_asset(asset)


@router.post("/register", response_model=MediaAssetRead, status_code=201)
async def register_media(body: MediaRegister, coach: CurrentCoach, db: DbSession):
    if not content_type_allowed(body.content_type):
        raise HTTPException(status_code=400, detail="Unsupported content type")
    url_str = str(body.public_url)
    if len(url_str) > 512:
        raise HTTPException(status_code=400, detail="URL too long")
    if not is_safe_public_url(url_str):
        raise HTTPException(status_code=400, detail="Invalid public URL")

    asset = MediaAsset(
        coach_id=coach.id,
        storage_provider=body.storage_provider,
        storage_path=url_str,
        content_type=body.content_type[:128],
        byte_size=body.byte_size,
        original_filename=body.original_filename,
    )
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    return serialize_media_asset(asset)
