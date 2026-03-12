"""ARQ (Async Redis Queue) task system - Cross-platform task queue.

ARQ is chosen for:
- True cross-platform support (Windows/macOS/Linux) - no fork dependency
- Native asyncio integration with FastAPI
- 7x faster than RQ, 2-3x faster than Celery
- Simple API, easy to maintain

Task Categories:
1. Real-time data refresh (high priority)
2. Scheduled monitoring tasks (normal priority)
3. Batch processing (low priority)
"""

import logging
from typing import Optional
from arq import create_pool
from arq.connections import RedisSettings, ArqRedis
from app.config import settings

logger = logging.getLogger(__name__)

# Redis settings for ARQ
ARQ_REDIS_SETTINGS = RedisSettings(
    host=getattr(settings, 'REDIS_HOST', 'localhost'),
    port=getattr(settings, 'REDIS_PORT', 6379),
    database=getattr(settings, 'REDIS_DB', 0),
)

# Global ARQ pool (initialized on startup)
_arq_pool: Optional[ArqRedis] = None


async def get_arq_pool() -> ArqRedis:
    """Get or create ARQ Redis pool."""
    global _arq_pool
    if _arq_pool is None:
        _arq_pool = await create_pool(ARQ_REDIS_SETTINGS)
    return _arq_pool


async def close_arq_pool():
    """Close ARQ Redis pool."""
    global _arq_pool
    if _arq_pool is not None:
        await _arq_pool.close()
        _arq_pool = None


# ═══════════════════════════════════════════════════════════════════════════
# Task Functions (executed by ARQ workers)
# ═══════════════════════════════════════════════════════════════════════════

async def refresh_author_info_task(ctx, sec_uid: str) -> dict:
    """
    ARQ task: Fetch complete author info and update database.

    Args:
        ctx: ARQ context (provides Redis connection, job info, etc.)
        sec_uid: Author's sec_uid

    Returns:
        dict: Task result with success status
    """
    from app.database import AsyncSessionLocal
    from app.core.crawler import fetch_author_info
    from app.services.entity_ssot_service import upsert_author_ssot
    from app.services import arq_progress_service
    from app.core.arq_retry_helper import retry_with_backoff, update_entity_retry_count
    from datetime import datetime

    task_id = ctx.get('job_id', sec_uid)

    # Create progress record
    async with AsyncSessionLocal() as db:
        await arq_progress_service.create_task_progress(
            db, task_id, "refresh_author", sec_uid, ""
        )
        await arq_progress_service.update_task_progress(db, task_id, status="running", progress=10)

    async def _fetch_and_update():
        author_data = await fetch_author_info(sec_uid)
        if not author_data:
            raise Exception("No data returned")

        async with AsyncSessionLocal() as db:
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
            author.is_monitoring = True
            author.last_seen_at = datetime.utcnow()
            if not author.first_seen_at:
                author.first_seen_at = datetime.utcnow()
            await db.commit()
            return author, author_data

    try:
        success, result = await retry_with_backoff(_fetch_and_update, max_retries=3)

        async with AsyncSessionLocal() as db:
            if success:
                author, author_data = result
                await update_entity_retry_count(db, "author", author.id, True)
                await arq_progress_service.update_task_progress(db, task_id, status="completed")

                # Sync to discovered_authors
                from app.services.author_sync_service import sync_author_to_discovered
                await sync_author_to_discovered(db, sec_uid)
            else:
                await arq_progress_service.update_task_progress(
                    db, task_id, status="failed", error_message=str(result)
                )
                return {"success": False, "sec_uid": sec_uid, "error": result}

        if not success:
            return {"success": False, "sec_uid": sec_uid, "error": result}

        logger.info(f"[ARQ] Successfully refreshed author {sec_uid}: {author_data.get('nickname')}")
        return {"success": True, "sec_uid": sec_uid, "nickname": author_data.get("nickname")}

    except Exception as e:
        logger.error(f"[ARQ] Failed to refresh author {sec_uid}: {e}", exc_info=True)
        async with AsyncSessionLocal() as db:
            await arq_progress_service.update_task_progress(
                db, task_id, status="failed", error_message=str(e)
            )
        return {"success": False, "sec_uid": sec_uid, "error": str(e)}


async def refresh_video_stats_task(ctx, aweme_id: str) -> dict:
    """
    ARQ task: Refresh video statistics (play count, like count, etc.).

    Args:
        ctx: ARQ context
        aweme_id: Video's aweme_id

    Returns:
        dict: Task result
    """
    from app.database import AsyncSessionLocal
    from app.core.crawler import fetch_video_detail
    from app.services.entity_ssot_service import upsert_video_ssot
    from app.services import arq_progress_service
    from app.core.arq_retry_helper import retry_with_backoff, update_entity_retry_count
    from sqlalchemy import select
    from app.models.video import Video

    task_id = ctx.get('job_id', aweme_id)

    async with AsyncSessionLocal() as db:
        await arq_progress_service.create_task_progress(db, task_id, "refresh_video", aweme_id, "")
        await arq_progress_service.update_task_progress(db, task_id, status="running", progress=10)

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

        async with AsyncSessionLocal() as db:
            if success:
                video, video_data = result
                if video:
                    await update_entity_retry_count(db, "video", video.id, True)
                await arq_progress_service.update_task_progress(db, task_id, status="completed")
            else:
                await arq_progress_service.update_task_progress(db, task_id, status="failed", error_message=str(result))
                return {"success": False, "aweme_id": aweme_id, "error": result}

        if not success:
            return {"success": False, "aweme_id": aweme_id, "error": result}

        # Trigger comment fetch if video has comments
        video, video_data = result
        if video and video_data.get("comment_count", 0) > 0:
            pool = await get_arq_pool()
            await pool.enqueue_job('fetch_and_analyze_comments_task', aweme_id)
            logger.info(f"[ARQ] Triggered comment fetch for video {aweme_id}")

        logger.info(f"[ARQ] Successfully refreshed video {aweme_id}")
        return {"success": True, "aweme_id": aweme_id}

    except Exception as e:
        logger.error(f"[ARQ] Failed to refresh video {aweme_id}: {e}", exc_info=True)
        async with AsyncSessionLocal() as db:
            await arq_progress_service.update_task_progress(db, task_id, status="failed", error_message=str(e))
        return {"success": False, "aweme_id": aweme_id, "error": str(e)}


async def fetch_and_analyze_comments_task(ctx, aweme_id: str) -> dict:
    """
    ARQ task: Fetch video comments and analyze intention rate.

    Args:
        ctx: ARQ context
        aweme_id: Video's aweme_id

    Returns:
        dict: Task result with intention analysis
    """
    from app.database import AsyncSessionLocal
    from app.core.crawler import fetch_video_comments
    from app.models.video import Video
    from app.models.comment import Comment
    from app.models.author import Author
    from app.services.intention_service import IntentionService
    from app.services import arq_progress_service
    from app.core.arq_retry_helper import retry_with_backoff, update_entity_retry_count
    from sqlalchemy import select
    from datetime import datetime, timedelta

    task_id = ctx.get('job_id', aweme_id)

    async with AsyncSessionLocal() as db:
        await arq_progress_service.create_task_progress(db, task_id, "fetch_comments", aweme_id, "")
        await arq_progress_service.update_task_progress(db, task_id, status="running", progress=10)

    async def _fetch_and_save():
        async with AsyncSessionLocal() as db:
            result = await db.execute(select(Video).where(Video.aweme_id == aweme_id))
            video = result.scalar_one_or_none()
            if not video:
                raise Exception("Video not found")

            if video.comments_fetched_at:
                time_since_fetch = datetime.utcnow() - video.comments_fetched_at
                if time_since_fetch < timedelta(hours=24):
                    return {"skipped": True, "reason": "Recently fetched"}

            comments_data = await fetch_video_comments(aweme_id, max_pages=5)
            if not comments_data:
                video.comments_fetched_at = datetime.utcnow()
                await db.commit()
                return {"comment_count": 0}

            saved_count = 0
            for comment_data in comments_data:
                await _save_comment_from_task(db, video.id, aweme_id, comment_data)
                saved_count += 1
                for reply_data in comment_data.get("replies", []):
                    await _save_comment_from_task(db, video.id, aweme_id, reply_data)
                    saved_count += 1

            video.comments_fetched_at = datetime.utcnow()
            await db.commit()
            return {"comment_count": saved_count, "video_id": video.id}

    try:
        success, result = await retry_with_backoff(_fetch_and_save, max_retries=3)

        async with AsyncSessionLocal() as db:
            if success:
                if result.get("skipped"):
                    await arq_progress_service.update_task_progress(db, task_id, status="completed")
                    return {"success": True, "aweme_id": aweme_id, "skipped": True}

                video_result = await db.execute(select(Video).where(Video.aweme_id == aweme_id))
                video = video_result.scalar_one_or_none()
                if video:
                    await update_entity_retry_count(db, "video", video.id, True)
                await arq_progress_service.update_task_progress(db, task_id, status="completed")
                logger.info(f"[ARQ] Saved {result['comment_count']} comments for video {aweme_id}")
                return {"success": True, "aweme_id": aweme_id, "comment_count": result['comment_count']}
            else:
                await arq_progress_service.update_task_progress(db, task_id, status="failed", error_message=str(result))
                return {"success": False, "aweme_id": aweme_id, "error": result}

    except Exception as e:
        logger.error(f"[ARQ] Failed to fetch/analyze comments for video {aweme_id}: {e}", exc_info=True)
        async with AsyncSessionLocal() as db:
            await arq_progress_service.update_task_progress(db, task_id, status="failed", error_message=str(e))
        return {"success": False, "aweme_id": aweme_id, "error": str(e)}


async def _save_comment_from_task(db, video_id: int, aweme_id: str, data: dict):
    """Save or update a single comment (helper for ARQ task)."""
    from app.models.comment import Comment
    from sqlalchemy import select
    from datetime import datetime

    stmt = select(Comment).where(Comment.comment_id == data["comment_id"])
    result = await db.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        # Update metrics
        existing.digg_count = data.get("digg_count", 0)
        existing.reply_count = data.get("reply_count", 0)
    else:
        # Create new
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


async def batch_refresh_authors_task(ctx, sec_uids: list[str]) -> dict:
    """
    ARQ task: Batch refresh multiple authors.

    Args:
        ctx: ARQ context
        sec_uids: List of author sec_uids

    Returns:
        dict: Batch task result
    """
    results = []
    for sec_uid in sec_uids:
        result = await refresh_author_info_task(ctx, sec_uid)
        results.append(result)

    success_count = sum(1 for r in results if r.get("success"))
    logger.info(f"[ARQ] Batch refresh completed: {success_count}/{len(sec_uids)} succeeded")

    return {
        "success": True,
        "total": len(sec_uids),
        "succeeded": success_count,
        "failed": len(sec_uids) - success_count,
        "results": results
    }


# ═══════════════════════════════════════════════════════════════════════════
# ARQ Worker Configuration
# ═══════════════════════════════════════════════════════════════════════════

class WorkerSettings:
    """ARQ worker settings."""

    redis_settings = ARQ_REDIS_SETTINGS

    # Task functions
    functions = [
        refresh_author_info_task,
        refresh_video_stats_task,
        fetch_and_analyze_comments_task,
        batch_refresh_authors_task,
    ]

    # Worker configuration
    max_jobs = 10  # Max concurrent jobs per worker
    job_timeout = 300  # 5 minutes timeout per job
    keep_result = 3600  # Keep results for 1 hour

    # Retry configuration
    max_tries = 3  # Retry failed jobs up to 3 times
    retry_jobs = True

    # Health check
    health_check_interval = 60  # Check worker health every 60s


# ═══════════════════════════════════════════════════════════════════════════
# Helper Functions for Enqueuing Tasks
# ═══════════════════════════════════════════════════════════════════════════

async def enqueue_author_refresh(sec_uid: str, priority: str = "normal") -> str:
    """
    Enqueue author refresh task.

    Args:
        sec_uid: Author's sec_uid
        priority: Task priority (not used in ARQ, but kept for API compatibility)

    Returns:
        str: Job ID
    """
    pool = await get_arq_pool()
    job = await pool.enqueue_job('refresh_author_info_task', sec_uid)
    logger.info(f"[ARQ] Enqueued author refresh for {sec_uid}, job_id={job.job_id}")
    return job.job_id


async def enqueue_video_refresh(aweme_id: str) -> str:
    """Enqueue video stats refresh task."""
    pool = await get_arq_pool()
    job = await pool.enqueue_job('refresh_video_stats_task', aweme_id)
    logger.info(f"[ARQ] Enqueued video refresh for {aweme_id}, job_id={job.job_id}")
    return job.job_id


async def enqueue_batch_author_refresh(sec_uids: list[str]) -> str:
    """Enqueue batch author refresh task."""
    pool = await get_arq_pool()
    job = await pool.enqueue_job('batch_refresh_authors_task', sec_uids)
    logger.info(f"[ARQ] Enqueued batch refresh for {len(sec_uids)} authors, job_id={job.job_id}")
    return job.job_id


async def enqueue_comments_fetch(aweme_id: str) -> str:
    """Enqueue comments fetch and analysis task."""
    pool = await get_arq_pool()
    job = await pool.enqueue_job('fetch_and_analyze_comments_task', aweme_id)
    logger.info(f"[ARQ] Enqueued comments fetch for {aweme_id}, job_id={job.job_id}")
    return job.job_id


async def get_job_status(job_id: str) -> Optional[dict]:
    """
    Get job status by ID.

    Returns:
        dict: Job status info or None if not found
    """
    from arq.jobs import Job

    try:
        pool = await get_arq_pool()
        job = Job(job_id, pool)
        info = await job.info()

        if info is None:
            return None

        return {
            'id': job_id,
            'status': info.job_status.value if info.job_status else 'unknown',
            'result': info.result,
            'enqueue_time': info.enqueue_time.isoformat() if info.enqueue_time else None,
            'start_time': info.start_time.isoformat() if info.start_time else None,
            'finish_time': info.finish_time.isoformat() if info.finish_time else None,
        }
    except Exception as e:
        logger.error(f"Failed to fetch job {job_id}: {e}")
        return None
