"""Intention data cache service."""

import logging
from datetime import datetime
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.author import Author
from app.models.video import Video
from app.models.comment import Comment

logger = logging.getLogger(__name__)


async def update_intention_cache(db: AsyncSession, author_id: int) -> dict:
    """Update intention data cache for an author.

    Calculates:
    - avg_intention_count: Average intention comments per video (only videos with intention comments)
    - intention_work_rate: Percentage of videos with intention comments

    Returns the calculated values.
    """
    # Get all videos for this author
    videos_result = await db.execute(
        select(Video).where(Video.author_id == author_id)
    )
    videos = list(videos_result.scalars().all())

    if not videos:
        return {"avg_intention_count": 0.0, "intention_work_rate": 0.0}

    total_videos = len(videos)
    videos_with_intention = 0
    total_intention_count = 0

    # Check each video for intention comments
    for video in videos:
        # Count intention comments (simple keyword matching)
        intention_result = await db.execute(
            select(func.count(Comment.id)).where(
                Comment.video_id == video.id,
                Comment.text.like('%多少钱%') |
                Comment.text.like('%怎么买%') |
                Comment.text.like('%链接%') |
                Comment.text.like('%同款%')
            )
        )
        intention_count = intention_result.scalar() or 0

        if intention_count > 0:
            videos_with_intention += 1
            total_intention_count += intention_count

    # Calculate metrics
    avg_intention_count = (total_intention_count / videos_with_intention) if videos_with_intention > 0 else 0.0
    intention_work_rate = (videos_with_intention / total_videos * 100) if total_videos > 0 else 0.0

    # Update author cache
    author = await db.get(Author, author_id)
    if author:
        author.avg_intention_count = round(avg_intention_count, 2)
        author.intention_work_rate = round(intention_work_rate, 2)
        author.intention_cache_updated_at = datetime.utcnow()
        await db.commit()

    return {
        "avg_intention_count": round(avg_intention_count, 2),
        "intention_work_rate": round(intention_work_rate, 2)
    }
