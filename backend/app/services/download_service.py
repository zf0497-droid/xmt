"""Video download service."""

import os
import logging
from datetime import datetime
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.video import Video
from app.models.download import DownloadTask
from app.config import settings
from app.services.entity_ssot_service import upsert_video_ssot

logger = logging.getLogger(__name__)

DOWNLOAD_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://www.douyin.com/",
}


async def download_video(db: AsyncSession, video_id: int) -> Optional[DownloadTask]:
    """Download a video and save to local storage."""
    from app.services.video_service import ensure_fresh_video_url

    result = await db.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        return None

    # Ensure we have a fresh (non-expired) URL
    if not video.video_url:
        await ensure_fresh_video_url(db, video)
    if not video.video_url:
        return None

    # Create download task
    task = DownloadTask(
        video_id=video.id,
        status="downloading",
        progress=0,
    )
    db.add(task)
    await db.flush()

    try:
        # Prepare download path
        download_dir = settings.download_dir
        os.makedirs(download_dir, exist_ok=True)

        filename = f"{video.aweme_id}.mp4"
        filepath = os.path.join(download_dir, filename)

        # Download with streaming
        async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
            async with client.stream("GET", video.video_url, headers=DOWNLOAD_HEADERS) as resp:
                if resp.status_code != 200:
                    raise Exception(f"Download failed: HTTP {resp.status_code}")

                total_size = int(resp.headers.get("content-length", 0))
                downloaded = 0

                with open(filepath, "wb") as f:
                    async for chunk in resp.aiter_bytes(chunk_size=65536):
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total_size > 0:
                            task.progress = min(99, int(downloaded / total_size * 100))

        # Update task
        file_size = os.path.getsize(filepath)
        task.status = "completed"
        task.progress = 100
        task.file_path = filepath
        task.file_size = file_size
        task.completed_at = datetime.utcnow()

        # Update video record (SSOT)
        await upsert_video_ssot(
            db,
            aweme_id=video.aweme_id,
            author_id=video.author_id,
            is_downloaded=True,
            download_path=filepath,
        )

        await db.commit()
        logger.info(f"Downloaded video {video.aweme_id} to {filepath}")
        return task

    except Exception as e:
        task.status = "failed"
        task.error_message = str(e)
        await db.commit()
        logger.error(f"Download failed for video {video.aweme_id}: {e}")
        return task


async def get_download_tasks(
    db: AsyncSession,
    video_id: Optional[int] = None,
    status: Optional[str] = None,
) -> list:
    """Get download tasks."""
    query = select(DownloadTask).order_by(DownloadTask.created_at.desc())
    if video_id:
        query = query.where(DownloadTask.video_id == video_id)
    if status:
        query = query.where(DownloadTask.status == status)

    result = await db.execute(query)
    return list(result.scalars().all())
