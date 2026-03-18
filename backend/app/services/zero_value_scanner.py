"""Scan and retry zero-value data."""

import logging
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.author import Author
from app.models.video import Video
from app.services.task_worker_service import enqueue_task

logger = logging.getLogger(__name__)


async def scan_and_retry_zero_value_data(db: AsyncSession) -> dict:
    """Scan for zero-value data and enqueue retry tasks."""
    # Scan authors with zero values
    result = await db.execute(
        select(Author).where(
            or_(
                Author.follower_count == 0,
                Author.aweme_count == 0,
                Author.nickname == ""
            )
        ).where(Author.consecutive_fail_count < 3)
    )
    zero_authors = result.scalars().all()

    author_count = 0
    for author in zero_authors:
        await enqueue_task(
            db, "author_info", author.id,
            target_name=author.nickname or str(author.id),
            priority=50, triggered_by="scanner",
        )
        author_count += 1

    # Scan videos with zero values
    result = await db.execute(
        select(Video).where(
            or_(
                Video.play_count == 0,
                Video.digg_count == 0
            )
        ).where(Video.consecutive_fail_count < 3).limit(100)
    )
    zero_videos = result.scalars().all()

    video_count = 0
    for video in zero_videos:
        await enqueue_task(
            db, "video_detail", video.id,
            target_name=(video.desc or "")[:50] or video.aweme_id,
            priority=50, triggered_by="scanner",
        )
        video_count += 1

    logger.info(f"[Scan] Enqueued {author_count} authors and {video_count} videos for retry")

    return {
        "success": True,
        "enqueued_authors": author_count,
        "enqueued_videos": video_count
    }
