"""Batch comment fetching service."""

import logging
import asyncio
from datetime import datetime, timedelta
from typing import List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.video import Video
from app.models.comment import Comment
from app.core.crawler import fetch_video_comments
from app.database import AsyncSessionLocal

logger = logging.getLogger(__name__)


async def batch_fetch_comments(max_videos: int = 20):
    """Fetch comments for videos needing updates.

    Processes up to max_videos every call, with intelligent deduplication.
    """
    async with AsyncSessionLocal() as db:
        # Find videos needing comment fetch (no comments or old data)
        cutoff = datetime.utcnow() - timedelta(hours=24)

        stmt = (
            select(Video)
            .outerjoin(Comment, Video.id == Comment.video_id)
            .where(
                (Comment.id.is_(None)) |  # No comments yet
                (Video.updated_at < cutoff)  # Old data
            )
            .group_by(Video.id)
            .order_by(Video.publish_time.desc())
            .limit(max_videos)
        )

        result = await db.execute(stmt)
        videos = result.scalars().all()

        if not videos:
            logger.info("No videos need comment fetching")
            return

        logger.info(f"Fetching comments for {len(videos)} videos")

        for video in videos:
            try:
                # Fetch comments from Douyin
                comments_data = await fetch_video_comments(video.aweme_id, max_pages=5)

                if not comments_data:
                    continue

                # Save top-level comments
                for comment_data in comments_data:
                    await _save_comment(db, video.id, video.aweme_id, comment_data)

                    # Save replies
                    for reply_data in comment_data.get("replies", []):
                        await _save_comment(db, video.id, video.aweme_id, reply_data)

                await db.commit()
                logger.info(f"Saved {len(comments_data)} comments for video {video.aweme_id}")

            except Exception as e:
                logger.error(f"Failed to fetch comments for {video.aweme_id}: {e}")
                await db.rollback()

            await asyncio.sleep(0.5)


async def _save_comment(db: AsyncSession, video_id: int, aweme_id: str, data: dict):
    """Save or update a single comment."""
    from datetime import datetime

    stmt = select(Comment).where(Comment.comment_id == data["comment_id"])
    result = await db.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        # Update metrics
        existing.digg_count = data["digg_count"]
        existing.reply_count = data["reply_count"]
    else:
        # Convert Unix timestamp to datetime
        create_time = data.get("create_time")
        if create_time and isinstance(create_time, int):
            create_time = datetime.fromtimestamp(create_time)

        # Create new
        comment = Comment(
            video_id=video_id,
            aweme_id=aweme_id,
            comment_id=data["comment_id"],
            parent_comment_id=data.get("parent_comment_id"),
            text=data["text"],
            user_nickname=data["user_nickname"],
            user_sec_uid=data["user_sec_uid"],
            digg_count=data["digg_count"],
            reply_count=data["reply_count"],
            create_time=create_time,
        )
        db.add(comment)


async def fetch_and_store_comments(db: AsyncSession, video: Video, force: bool = False, full_fetch: bool = False):
    """Fetch and store comments for a single video.

    Args:
        full_fetch: If True, fetch all pages without limit (for manual triggers).
    """
    try:
        comments_data = await fetch_video_comments(video.aweme_id, max_pages=5, full_fetch=full_fetch)

        if not comments_data:
            # 区分"视频确实没有评论"和"被反爬返回空"
            if video.comment_count and video.comment_count > 0:
                # 有评论数但获取为空 → 可能被反爬，不标记成功，下次重试
                logger.warning(
                    f"Video {video.aweme_id} has {video.comment_count} comments "
                    f"but fetched 0 — possible anti-crawl, will retry"
                )
                return
            else:
                # 视频真的没评论
                video.comments_fetched_at = datetime.utcnow()
                return

        for comment_data in comments_data:
            await _save_comment(db, video.id, video.aweme_id, comment_data)

            for reply_data in comment_data.get("replies", []):
                await _save_comment(db, video.id, video.aweme_id, reply_data)

        video.comments_fetched_at = datetime.utcnow()
        logger.info(f"Saved {len(comments_data)} comments for video {video.aweme_id}")

    except Exception as e:
        logger.error(f"Failed to fetch comments for {video.aweme_id}: {e}", exc_info=True)
        raise

