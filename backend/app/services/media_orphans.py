import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.media_util import delete_local_file_if_exists
from app.models.coach import Coach
from app.models.media_asset import ExerciseMedia, MediaAsset
from app.services import supabase_storage

log = logging.getLogger(__name__)


async def delete_asset_if_unreferenced(db: AsyncSession, asset_id: int) -> None:
    cnt = await db.scalar(
        select(func.count()).select_from(ExerciseMedia).where(ExerciseMedia.media_asset_id == asset_id)
    )
    if cnt and cnt > 0:
        return
    used_logo = await db.scalar(
        select(func.count()).select_from(Coach).where(Coach.logo_media_asset_id == asset_id)
    )
    if used_logo and used_logo > 0:
        return
    res = await db.execute(select(MediaAsset).where(MediaAsset.id == asset_id))
    asset = res.scalar_one_or_none()
    if not asset:
        return
    if asset.storage_provider == "local":
        delete_local_file_if_exists(asset.storage_path)
    elif asset.storage_provider == "supabase":
        try:
            await supabase_storage.delete_object(asset.storage_path)
        except supabase_storage.StorageError:
            # Keep the delete going; an orphaned object costs storage, not correctness.
            log.warning("Could not delete storage object %s", asset.storage_path, exc_info=True)
    await db.delete(asset)
