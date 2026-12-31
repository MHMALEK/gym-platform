"""Private storage for body photos.

Unlike exercise media (public-read bucket, permanent URLs), these are only ever
served through the API, which checks on every request that the caller is the client
in the photo or their coach. No URL to the file itself is handed out.

Uploads are re-encoded: that proves the bytes are an image, drops EXIF metadata
(phones embed the GPS position), and keeps files far below Vercel's 4.5 MB body cap.
"""

import asyncio
import io
import uuid
from pathlib import Path

from PIL import Image, ImageOps

from app.core.config import settings
from app.services import supabase_storage
from app.services.supabase_storage import StorageError

MAX_UPLOAD_BYTES = 4 * 1024 * 1024
MAX_PIXELS = 50_000_000
MAX_SIDE = 1600
CONTENT_TYPE = "image/jpeg"


class InvalidPhoto(ValueError):
    pass


def _reencode(data: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as img:
            # Checked from the header, before any pixels are decoded.
            if img.width * img.height > MAX_PIXELS:
                raise InvalidPhoto("Photo is too large")
            img.draft("RGB", (MAX_SIDE, MAX_SIDE))
            out = ImageOps.exif_transpose(img).convert("RGB")
            out.thumbnail((MAX_SIDE, MAX_SIDE))
            # A fresh image carries no metadata from the original.
            clean = Image.new("RGB", out.size)
            clean.paste(out)
            buf = io.BytesIO()
            clean.save(buf, "JPEG", quality=85, optimize=True)
            return buf.getvalue()
    except InvalidPhoto:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise InvalidPhoto("Not a readable photo") from e


async def reencode_photo(data: bytes) -> bytes:
    return await asyncio.to_thread(_reencode, data)


def _local_path(path: str) -> Path:
    base = settings.private_upload_dir.resolve()
    target = (base / path).resolve()
    if not target.is_relative_to(base):
        raise StorageError("Invalid storage path")
    return target


async def store(client_id: int, data: bytes) -> tuple[str, str]:
    """Save the photo; returns (storage_provider, storage_path)."""
    path = f"clients/{client_id}/{uuid.uuid4().hex}.jpg"
    if settings.supabase_storage_enabled:
        await supabase_storage.upload_private(path, data, CONTENT_TYPE)
        return "supabase", path
    if settings.is_production:
        raise StorageError("Private storage is not configured")
    target = _local_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return "local", path


async def load(provider: str, path: str) -> bytes | None:
    if provider == "supabase":
        return await supabase_storage.download_private(path)
    target = _local_path(path)
    return target.read_bytes() if target.is_file() else None


async def remove(provider: str, path: str) -> None:
    """Raises StorageError if the file may still exist."""
    if provider == "supabase":
        await supabase_storage.delete_private(path)
    else:
        _local_path(path).unlink(missing_ok=True)
