"""Task functions - business logic for data sync tasks.

These functions are called by TaskWorker (PostgreSQL queue).
Each function handles a specific data sync operation.

Task Categories:
1. Real-time data refresh (priority=10, manual)
2. Scheduled monitoring tasks (priority=50)
3. Batch processing (priority=100, pipeline/backfill)
"""

import logging
from typing import Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


async def _check_batch_quota() -> bool:
    """检查批次配额。返回True=允许，False=批次已满。"""
    try:
        from app.services.rate_limiter_service import get_batch_limiter
        return await get_batch_limiter().acquire()
    except Exception:
        return True


async def refresh_author_info_task(sec_uid: str) -> dict:
    """Fetch complete author info and update database."""
    if not await _check_batch_quota():
        return {"success": False, "skipped": True, "reason": "batch_limit_reached"}

    from app.database import AsyncSessionLocal
    from app.core.crawler import fetch_author_info
    from app.services.entity_ssot_service import upsert_author_ssot
    from app.core.arq_retry_helper import retry_with_backoff, update_entity_retry_count
    from sqlalchemy import select
    from app.models.author import Author

    # Check if author exists and is still being monitored
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Author).where(Author.sec_uid == sec_uid))
        existing_author = result.scalar_one_or_none()
        if existing_author is None:
            return {"success": False, "skipped": True, "reason": "author_not_found"}
        if not existing_author.is_monitoring:
            return {"success": False, "skipped": True, "reason": "monitoring_disabled"}

    async def _fetch_and_update():
        author_data = await fetch_author_info(sec_uid)
        if not author_data:
            raise Exception("No data returned")

        async with AsyncSessionLocal() as db:
            result = await db.execute(select(Author).where(Author.sec_uid == sec_uid))
            check_author = result.scalar_one_or_none()
            if not check_author:
                raise Exception("Author was deleted during task execution")
            if not check_author.is_monitoring:
                raise Exception("Author monitoring was disabled during task execution")

            author = await upsert_author_ssot(
                db,
                sec_uid=sec_uid,
                nickname=author_data.get("nickname", ""),
                avatar_url=author_data.get("avatar_url", ""),
                follower_count=author_data.get("follower_count", 0),
                following_count=author_data.get("following_count", 0),
                aweme_count=author_data.get("aweme_count", 0),
                total_favorited=author_data.get("total_favorited", 0),
                signature=author_data.get("signature", ""),
                unique_id=author_data.get("unique_id", ""),
            )
            author.search_discovered = True
            author.last_seen_at = datetime.utcnow()
            if not author.first_seen_at:
                author.first_seen_at = datetime.utcnow()
            await db.commit()
            return author, author_data

    try:
        success, result = await retry_with_backoff(_fetch_and_update, max_retries=3)
        if success:
            author, author_data = result

            async with AsyncSessionLocal() as db:
                await update_entity_retry_count(db, "author", author.id, True)
                # Sync to discovered_authors
                from app.services.author_sync_service import sync_author_to_discovered
                await sync_author_to_discovered(db, sec_uid)

                # Enqueue comment tasks for videos
                from app.config import settings as app_settings
                from app.models.video import Video
                from app.services.task_worker_service import enqueue_task

                video_limit = app_settings.refresh_video_limit_per_author
                video_result = await db.execute(
                    select(Video)
                    .where(Video.author_id == author.id)
                    .order_by(Video.create_time.desc())
                    .limit(video_limit)
                )
                videos = video_result.scalars().all()
                queued_count = 0
                for video in videos:
                    if video.comment_count > 0:
                        await enqueue_task(
                            db, "comments", video.id,
                            target_name=(video.desc or "")[:50] or video.aweme_id,
                            priority=100, triggered_by="auto",
                        )
                        queued_count += 1

            logger.info(f"Refreshed author {sec_uid}: {author_data.get('nickname')}, queued {queued_count} comment tasks")
            return {"success": True, "sec_uid": sec_uid, "nickname": author_data.get("nickname"), "videos_queued": queued_count}
        else:
            return {"success": False, "sec_uid": sec_uid, "error": str(result)}

    except Exception as e:
        logger.error(f"Failed to refresh author {sec_uid}: {e}", exc_info=True)
        return {"success": False, "sec_uid": sec_uid, "error": str(e)}


async def refresh_video_stats_task(aweme_id: str) -> dict:
    """Refresh video statistics."""
    if not await _check_batch_quota():
        return {"success": False, "skipped": True, "reason": "batch_limit_reached"}

    from app.database import AsyncSessionLocal
    from app.core.crawler import fetch_video_detail
    from app.services.entity_ssot_service import upsert_video_ssot
    from app.core.arq_retry_helper import retry_with_backoff, update_entity_retry_count
    from sqlalchemy import select
    from app.models.video import Video

    async def _fetch_and_update():
        video_data = await fetch_video_detail(aweme_id)
        if not video_data:
            raise Exception("No data returned")

        async with AsyncSessionLocal() as db:
            await upsert_video_ssot(
                db,
                aweme_id=aweme_id,
                play_count=video_data.get("play_count", 0),
                digg_count=video_data.get("digg_count", 0),
                comment_count=video_data.get("comment_count", 0),
                share_count=video_data.get("share_count", 0),
                collect_count=video_data.get("collect_count", 0),
            )
            await db.commit()
            result = await db.execute(select(Video).where(Video.aweme_id == aweme_id))
            return result.scalar_one_or_none(), video_data

    try:
        success, result = await retry_with_backoff(_fetch_and_update, max_retries=3)
        if success:
            video, video_data = result
            async with AsyncSessionLocal() as db:
                if video:
                    await update_entity_retry_count(db, "video", video.id, True)
                # Trigger comment fetch if video has comments
                if video and video_data.get("comment_count", 0) > 0:
                    from app.services.task_worker_service import enqueue_task
                    await enqueue_task(
                        db, "comments", video.id,
                        target_name=(video.desc or "")[:50] or video.aweme_id,
                        priority=100, triggered_by="auto",
                    )
            logger.info(f"Refreshed video {aweme_id}")
            return {"success": True, "aweme_id": aweme_id}
        else:
            return {"success": False, "aweme_id": aweme_id, "error": str(result)}

    except Exception as e:
        logger.error(f"Failed to refresh video {aweme_id}: {e}", exc_info=True)
        return {"success": False, "aweme_id": aweme_id, "error": str(e)}


async def fetch_and_analyze_comments_task(aweme_id: str) -> dict:
    """Fetch video comments and analyze intention rate."""
    if not await _check_batch_quota():
        return {"success": False, "skipped": True, "reason": "batch_limit_reached"}

    from app.database import AsyncSessionLocal
    from app.core.crawler import fetch_video_comments
    from app.models.video import Video
    from app.models.comment import Comment
    from app.core.arq_retry_helper import retry_with_backoff, update_entity_retry_count
    from sqlalchemy import select

    async def _fetch_and_save():
        async with AsyncSessionLocal() as db:
            result = await db.execute(select(Video).where(Video.aweme_id == aweme_id))
            video = result.scalar_one_or_none()
            if not video:
                raise Exception("Video not found")

            if video.comments_fetched_at:
                from app.config import settings as app_settings
                cache_hours = app_settings.refresh_comment_cache_hours
                time_since_fetch = datetime.utcnow() - video.comments_fetched_at
                if time_since_fetch < timedelta(hours=cache_hours):
                    return {"skipped": True, "reason": "Recently fetched"}

            comments_data = await fetch_video_comments(aweme_id, max_pages=5)
            if not comments_data:
                video.comments_fetched_at = datetime.utcnow()
                await db.commit()
                return {"comment_count": 0}

            saved_count = 0
            for comment_data in comments_data:
                await _save_comment(db, video.id, aweme_id, comment_data)
                saved_count += 1
                for reply_data in comment_data.get("replies", []):
                    await _save_comment(db, video.id, aweme_id, reply_data)
                    saved_count += 1

            video.comments_fetched_at = datetime.utcnow()
            await db.commit()
            return {"comment_count": saved_count, "video_id": video.id}

    try:
        success, result = await retry_with_backoff(_fetch_and_save, max_retries=3)
        if success:
            if result.get("skipped"):
                return {"success": True, "aweme_id": aweme_id, "skipped": True}

            async with AsyncSessionLocal() as db:
                video_result = await db.execute(select(Video).where(Video.aweme_id == aweme_id))
                video = video_result.scalar_one_or_none()
                if video:
                    await update_entity_retry_count(db, "video", video.id, True)
                    # Update intention cache
                    from app.services.intention_cache_service import update_intention_cache
                    try:
                        await update_intention_cache(db, video.author_id)
                    except Exception as e:
                        logger.error(f"Failed to update intention cache: {e}")

            logger.info(f"Saved {result['comment_count']} comments for video {aweme_id}")
            return {"success": True, "aweme_id": aweme_id, "comment_count": result["comment_count"]}
        else:
            return {"success": False, "aweme_id": aweme_id, "error": str(result)}

    except Exception as e:
        logger.error(f"Failed to fetch comments for video {aweme_id}: {e}", exc_info=True)
        return {"success": False, "aweme_id": aweme_id, "error": str(e)}


async def _save_comment(db, video_id: int, aweme_id: str, data: dict):
    """Save or update a single comment."""
    from app.models.comment import Comment
    from sqlalchemy import select

    stmt = select(Comment).where(Comment.comment_id == data["comment_id"])
    result = await db.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        existing.digg_count = data.get("digg_count", 0)
        existing.reply_count = data.get("reply_count", 0)
    else:
        create_time = data.get("create_time")
        if create_time and isinstance(create_time, int):
            create_time = datetime.fromtimestamp(create_time)

        comment = Comment(
            video_id=video_id,
            aweme_id=aweme_id,
            comment_id=data["comment_id"],
            parent_comment_id=data.get("parent_comment_id"),
            text=data.get("text", ""),
            user_nickname=data.get("user_nickname", ""),
            user_sec_uid=data.get("user_sec_uid", ""),
            digg_count=data.get("digg_count", 0),
            reply_count=data.get("reply_count", 0),
            create_time=create_time,
        )
        db.add(comment)


async def daily_follower_snapshot_task() -> dict:
    """Record daily follower snapshots for all monitored authors."""
    from app.database import AsyncSessionLocal
    from app.models.author import Author
    from app.services.follower_snapshot_service import record_daily_snapshot
    from sqlalchemy import select

    try:
        async with AsyncSessionLocal() as db:
            result = await db.execute(select(Author).where(Author.is_monitoring == True))
            authors = result.scalars().all()

            success_count = 0
            for author in authors:
                if await record_daily_snapshot(db, author.id):
                    success_count += 1

            logger.info(f"Daily snapshot: {success_count}/{len(authors)} authors")
            return {"success": True, "count": success_count}
    except Exception as e:
        logger.error(f"Daily snapshot failed: {e}")
        return {"success": False, "error": str(e)}


async def backfill_intention_data_task() -> dict:
    """Batch backfill intention data for authors missing it."""
    from app.database import AsyncSessionLocal
    from app.models.author import Author
    from app.models.video import Video
    from app.config import settings as app_settings
    from app.services.task_worker_service import enqueue_task
    from sqlalchemy import select, or_

    try:
        async with AsyncSessionLocal() as db:
            batch_size = app_settings.backfill_batch_size
            if not app_settings.backfill_enabled:
                return {"success": True, "skipped": True, "reason": "disabled"}

            cutoff_date = datetime.utcnow() - timedelta(days=7)
            result = await db.execute(
                select(Author)
                .where(
                    Author.is_monitoring == True,
                    or_(
                        Author.intention_cache_updated_at.is_(None),
                        Author.intention_cache_updated_at < cutoff_date,
                    ),
                )
                .limit(batch_size)
            )
            authors = result.scalars().all()

            if not authors:
                return {"success": True, "authors_processed": 0, "videos_queued": 0}

            video_limit = app_settings.refresh_video_limit_per_author
            total_queued = 0

            for author in authors:
                video_result = await db.execute(
                    select(Video)
                    .where(Video.author_id == author.id)
                    .order_by(Video.create_time.desc())
                    .limit(video_limit)
                )
                videos = video_result.scalars().all()

                for video in videos:
                    if video.comment_count > 0 and not video.comments_fetched_at:
                        await enqueue_task(
                            db, "comments", video.id,
                            target_name=(video.desc or "")[:50] or video.aweme_id,
                            priority=100, triggered_by="backfill",
                        )
                        total_queued += 1

            logger.info(f"Backfill: {len(authors)} authors, queued {total_queued} videos")
            return {"success": True, "authors_processed": len(authors), "videos_queued": total_queued}

    except Exception as e:
        logger.error(f"Backfill intention data failed: {e}", exc_info=True)
        return {"success": False, "error": str(e)}


# ── Helper functions (backward-compatible API for scheduler and other callers) ──

async def enqueue_author_refresh(sec_uid: str, priority: int = 50) -> Optional[int]:
    """Enqueue author refresh task. Returns task_id."""
    from app.database import AsyncSessionLocal
    from app.services.task_worker_service import enqueue_task
    from sqlalchemy import select
    from app.models.author import Author

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Author).where(Author.sec_uid == sec_uid))
        author = result.scalar_one_or_none()
        if not author:
            logger.warning(f"Cannot enqueue refresh: author {sec_uid} not found")
            return None

        task_id = await enqueue_task(
            db, "author_info", author.id,
            target_name=author.nickname or str(author.id),
            priority=priority, triggered_by="scheduler",
        )
        return task_id


async def enqueue_video_refresh(aweme_id: str, priority: int = 50) -> Optional[int]:
    """Enqueue video stats refresh task."""
    from app.database import AsyncSessionLocal
    from app.services.task_worker_service import enqueue_task
    from sqlalchemy import select
    from app.models.video import Video

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Video).where(Video.aweme_id == aweme_id))
        video = result.scalar_one_or_none()
        if not video:
            return None

        task_id = await enqueue_task(
            db, "video_detail", video.id,
            target_name=(video.desc or "")[:50] or video.aweme_id,
            priority=priority, triggered_by="scheduler",
        )
        return task_id


async def enqueue_comments_fetch(aweme_id: str, priority: int = 100) -> Optional[int]:
    """Enqueue comments fetch task."""
    from app.database import AsyncSessionLocal
    from app.services.task_worker_service import enqueue_task
    from sqlalchemy import select
    from app.models.video import Video

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Video).where(Video.aweme_id == aweme_id))
        video = result.scalar_one_or_none()
        if not video:
            return None

        task_id = await enqueue_task(
            db, "comments", video.id,
            target_name=(video.desc or "")[:50] or video.aweme_id,
            priority=priority, triggered_by="auto",
        )
        return task_id
