"""Supabase Storage via its REST API, using the service-role key (server-side only).

Media lives in one public-read bucket under ``coaches/<coach_id>/``. The browser
uploads straight to Storage with a short-lived signed upload URL, so large
videos never pass through the API (Vercel caps request bodies at 4.5 MB).

Clients' progress photos live in a second, private bucket that only this module
touches, with the service-role key (see services/private_photos.py).
"""

from dataclasses import dataclass

import httpx

from app.core.config import settings
from app.core.media_util import ALLOWED_MEDIA_TYPES, supabase_public_url


class StorageError(Exception):
    pass


@dataclass(frozen=True)
class ObjectInfo:
    size: int
    content_type: str


def _base() -> str:
    return f"{settings.supabase_url.rstrip('/')}/storage/v1"


def _headers() -> dict[str, str]:
    key = settings.supabase_service_role_key
    return {"Authorization": f"Bearer {key}", "apikey": key}


def coach_prefix(coach_id: int) -> str:
    return f"coaches/{coach_id}/"


def public_url(path: str) -> str:
    return supabase_public_url(path)


_bucket_ready = False


async def _request(method: str, url: str, headers: dict[str, str] | None = None, **kwargs) -> httpx.Response:
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            return await client.request(method, url, headers={**_headers(), **(headers or {})}, **kwargs)
    except httpx.HTTPError as e:
        raise StorageError(f"Storage unreachable: {e}") from e


async def ensure_bucket() -> None:
    """Create the media bucket once per process if it does not exist yet."""
    global _bucket_ready
    if _bucket_ready:
        return
    res = await _request(
        "POST",
        f"{_base()}/bucket",
        json={
            "id": settings.supabase_storage_bucket,
            "name": settings.supabase_storage_bucket,
            "public": True,
            "file_size_limit": settings.media_max_upload_bytes,
            "allowed_mime_types": sorted(ALLOWED_MEDIA_TYPES),
        },
    )
    if res.status_code >= 400 and "already exists" not in res.text.lower():
        raise StorageError(f"Could not create bucket: {res.status_code} {res.text[:200]}")
    _bucket_ready = True


async def create_signed_upload(path: str) -> tuple[str, str]:
    """Return (absolute signed upload URL, token) for a new object at ``path``."""
    await ensure_bucket()
    res = await _request("POST", f"{_base()}/object/upload/sign/{settings.supabase_storage_bucket}/{path}")
    if res.status_code >= 400:
        raise StorageError(f"Could not sign upload: {res.status_code} {res.text[:200]}")
    data = res.json()
    return f"{_base()}{data['url']}", data["token"]


async def object_info(path: str) -> ObjectInfo | None:
    res = await _request("GET", f"{_base()}/object/info/{settings.supabase_storage_bucket}/{path}")
    if res.status_code in (400, 404):
        return None
    if res.status_code >= 400:
        raise StorageError(f"Could not read object: {res.status_code} {res.text[:200]}")
    data = res.json()
    meta = data.get("metadata") or {}
    size = data.get("size", meta.get("size"))
    ct = data.get("content_type") or meta.get("mimetype") or ""
    return ObjectInfo(size=int(size or 0), content_type=str(ct).lower())


async def delete_object(path: str) -> None:
    res = await _request(
        "DELETE",
        f"{_base()}/object/{settings.supabase_storage_bucket}",
        json={"prefixes": [path]},
    )
    if res.status_code >= 400:
        raise StorageError(f"Could not delete object: {res.status_code} {res.text[:200]}")


_private_bucket_ready = False


async def ensure_private_bucket() -> None:
    """Create the private bucket if needed, and refuse to use it if it is public."""
    global _private_bucket_ready
    if _private_bucket_ready:
        return
    bucket = settings.supabase_private_bucket
    res = await _request(
        "POST",
        f"{_base()}/bucket",
        json={"id": bucket, "name": bucket, "public": False, "allowed_mime_types": ["image/jpeg"]},
    )
    if res.status_code >= 400 and "already exists" not in res.text.lower():
        raise StorageError(f"Could not create bucket: {res.status_code} {res.text[:200]}")
    info = await _request("GET", f"{_base()}/bucket/{bucket}")
    if info.status_code >= 400:
        raise StorageError(f"Could not read bucket: {info.status_code} {info.text[:200]}")
    if info.json().get("public") is not False:
        raise StorageError(f"Bucket {bucket} is public; refusing to store private photos in it")
    _private_bucket_ready = True


async def upload_private(path: str, data: bytes, content_type: str) -> None:
    await ensure_private_bucket()
    res = await _request(
        "POST",
        f"{_base()}/object/{settings.supabase_private_bucket}/{path}",
        headers={"Content-Type": content_type},
        content=data,
    )
    if res.status_code >= 400:
        raise StorageError(f"Could not upload object: {res.status_code} {res.text[:200]}")


async def download_private(path: str) -> bytes | None:
    res = await _request("GET", f"{_base()}/object/authenticated/{settings.supabase_private_bucket}/{path}")
    if res.status_code in (400, 404):
        return None
    if res.status_code >= 400:
        raise StorageError(f"Could not read object: {res.status_code} {res.text[:200]}")
    return res.content


async def delete_private(path: str) -> None:
    """Deleting an object that is already gone succeeds."""
    res = await _request("DELETE", f"{_base()}/object/{settings.supabase_private_bucket}", json={"prefixes": [path]})
    if res.status_code >= 400:
        raise StorageError(f"Could not delete object: {res.status_code} {res.text[:200]}")
