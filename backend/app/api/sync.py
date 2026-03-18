"""Manual data sync API – triggers 4 types of data refresh tasks."""

import asyncio
import logging
import random
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Body
from pydantic import BaseModel
from sqlalchemy import select, func, delete, or_, and_, distinct
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, AsyncSessionLocal
from app.models.sync_task import SyncTask
from app.models.author import Author
from app.models.video import Video

logger = logging.getLogger(__name__)


def _get_backfill_config():
    """从配置读取回填参数。"""
    from app.config import settings
    return settings.backfill_sync_batch_size, settings.backfill_sync_batch_delay

router = APIRouter(prefix="/api/sync", tags=["sync"])


# ─────────────────────────────────────────────
# Pydantic schemas
# ─────────────────────────────────────────────

class BatchSyncItem(BaseModel):
    type: str   # author_info / video_list / comments / video_detail
    target_id: int


class SyncTaskResponse(BaseModel):
    id: int
    task_type: str
    source_type: str
    target_id: int
    target_name: str
    status: str
    error_msg: str
    triggered_by: str
    created_at: str
    updated_at: str
    finished_at: Optional[str]

    class Config:
        from_attributes = True


# ─────────────────────────────────────────────
# Helper: create a SyncTask record
# ─────────────────────────────────────────────

async def _create_task(
    db: AsyncSession, task_type: str, target_id: int, target_name: str = "",
    priority: int = 10, triggered_by: str = "manual",
) -> int:
    from app.services.task_worker_service import enqueue_task
    task_id = await enqueue_task(
        db, task_type, target_id,
        target_name=target_name,
        priority=priority,
        triggered_by=triggered_by,
    )
    return task_id


# ─────────────────────────────────────────────
# Retry helper with exponential backoff
# ─────────────────────────────────────────────

async def _with_retry(func, max_retries=3, base_delay=15, max_delay=120, backoff=2):
    """Wrap an async callable with retry + exponential backoff.

    Args:
        func: async callable returning a result (None = treat as failure to retry).
        max_retries: max retry attempts after initial try.
        base_delay: initial delay in seconds.
        max_delay: delay cap.
        backoff: delay multiplier per retry.
    """
    last_error = None
    for attempt in range(max_retries + 1):
        try:
            result = await func()
            if result is not None:
                return result
        except Exception as e:
            last_error = e
        if attempt < max_retries:
            delay = min(base_delay * (backoff ** attempt), max_delay)
            delay *= random.uniform(0.7, 1.3)  # jitter
            logger.info(f"Retry {attempt+1}/{max_retries}, waiting {delay:.0f}s")
            await asyncio.sleep(delay)
    if last_error:
        raise last_error
    return None


# ─────────────────────────────────────────────
# Background workers
# ─────────────────────────────────────────────

async def _run_author_info(task_id: int, author_id: int):
    """Fetch and store author info for a monitored author.

    Uses cookie pool rotation: picks the best available cookie from the DB pool,
    falling back to the global cookie if pool is empty.
    """
    async with AsyncSessionLocal() as db:
        task = await db.get(SyncTask, task_id)
        if not task:
            return
        task.status = "running"
        task.updated_at = datetime.utcnow()
        await db.commit()

        try:
            author = await db.get(Author, author_id)
            if not author:
                raise ValueError(f"Author {author_id} not found")

            # Get a cookie from the pool (rotates automatically)
            from app.services.cookie_pool_service import (
                get_best_cookie_for_monitor, report_cookie_success, report_cookie_failure,
            )
            pool_cookie = await get_best_cookie_for_monitor(db)

            from app.core.crawler import fetch_author_info
            from app.services.entity_ssot_service import upsert_author_ssot

            data = await fetch_author_info(author.sec_uid, cookie_str=pool_cookie)

            if not data:
                # Report failure to cookie pool health tracker
                if pool_cookie:
                    await report_cookie_failure(db, pool_cookie, task="monitor")
                    await db.commit()
                raise ValueError("fetch_author_info returned empty data")

            # Report success to cookie pool
            if pool_cookie:
                await report_cookie_success(db, pool_cookie, task="monitor")
                await db.commit()

            await upsert_author_ssot(
                db,
                sec_uid=author.sec_uid,
                nickname=data.get("nickname", ""),
                avatar_url=data.get("avatar_url", ""),
                signature=data.get("signature", ""),
                unique_id=data.get("unique_id", ""),
                follower_count=data.get("follower_count", 0),
                following_count=data.get("following_count", 0),
                aweme_count=data.get("aweme_count", 0),
                total_favorited=data.get("total_favorited", 0),
                ip_location=data.get("ip_location", ""),
            )
            await db.commit()

            task.status = "done"
            task.finished_at = datetime.utcnow()
            logger.info(f"[sync] author_info task {task_id} done for author {author_id}")
        except Exception as e:
            logger.error(f"[sync] author_info task {task_id} failed: {e}", exc_info=True)
            task.status = "failed"
            task.error_msg = str(e)
        finally:
            task.updated_at = datetime.utcnow()
            await db.commit()


async def _run_video_list(task_id: int, author_id: int):
    """Fetch all videos for an author, upsert them, and run full post-processing.

    Post-processing includes: new video detection, metrics snapshots,
    viral scoring, notifications, new_work recommendations, demand scoring.
    """
    async with AsyncSessionLocal() as db:
        task = await db.get(SyncTask, task_id)
        if not task:
            return
        task.status = "running"
        task.updated_at = datetime.utcnow()
        await db.commit()

        try:
            author = await db.get(Author, author_id)
            if not author:
                raise ValueError(f"Author {author_id} not found")

            from app.core.crawler import fetch_all_author_videos
            from app.services.monitor_helpers import post_process_video_list

            # Get a cookie from the pool
            from app.services.cookie_pool_service import (
                get_best_cookie_for_monitor, report_cookie_success, report_cookie_failure,
            )
            pool_cookie = await get_best_cookie_for_monitor(db)

            # 查询该博主已有的 aweme_id 集合，用于 API 翻页早停
            existing_ids_result = await db.execute(
                select(Video.aweme_id).where(Video.author_id == author_id)
            )
            known_ids = set(existing_ids_result.scalars().all())

            videos = await fetch_all_author_videos(
                author.sec_uid, cookie_str=pool_cookie,
                known_aweme_ids=known_ids if known_ids else None,
            )
            if videos is None:
                if pool_cookie:
                    await report_cookie_failure(db, pool_cookie, task="monitor")
                    await db.commit()
                raise ValueError("fetch_all_author_videos returned None")

            if pool_cookie:
                await report_cookie_success(db, pool_cookie, task="monitor")
                await db.commit()

            # Full post-processing (new video detection, viral, notifications, etc.)
            new_count = await post_process_video_list(db, author, videos)

            task.status = "done"
            task.finished_at = datetime.utcnow()
            logger.info(f"[sync] video_list task {task_id} done for author {author_id}, {len(videos)} videos, {new_count} new")
        except Exception as e:
            logger.error(f"[sync] video_list task {task_id} failed: {e}", exc_info=True)
            task.status = "failed"
            task.error_msg = str(e)
        finally:
            task.updated_at = datetime.utcnow()
            await db.commit()


async def _run_video_detail(task_id: int, video_id: int):
    """Fetch and update video detail/engagement metrics with full post-processing.

    Uses cookie pool rotation (same pattern as _run_author_info).
    Post-processing includes: SSOT update, metrics snapshot, viral score recalculation.
    """
    async with AsyncSessionLocal() as db:
        task = await db.get(SyncTask, task_id)
        if not task:
            return
        task.status = "running"
        task.updated_at = datetime.utcnow()
        await db.commit()

        try:
            video = await db.get(Video, video_id)
            if not video:
                raise ValueError(f"Video {video_id} not found")

            # Cookie pool rotation
            from app.services.cookie_pool_service import (
                get_best_cookie_for_monitor, report_cookie_success, report_cookie_failure,
            )
            pool_cookie = await get_best_cookie_for_monitor(db)

            from app.core.crawler import fetch_video_detail
            from app.services.monitor_helpers import post_process_video_detail

            async def _fetch():
                return await fetch_video_detail(video.aweme_id, cookie_str=pool_cookie)

            data = await _with_retry(_fetch, max_retries=3, base_delay=15)
            if not data:
                if pool_cookie:
                    await report_cookie_failure(db, pool_cookie, task="monitor")
                    await db.commit()
                raise ValueError("fetch_video_detail returned empty data")

            # Report success to cookie pool
            if pool_cookie:
                await report_cookie_success(db, pool_cookie, task="monitor")
                await db.commit()

            # Full post-processing (SSOT, metrics snapshot, viral score)
            await post_process_video_detail(db, video, data)

            task.status = "done"
            task.finished_at = datetime.utcnow()
            logger.info(f"[sync] video_detail task {task_id} done for video {video_id}")
        except Exception as e:
            logger.error(f"[sync] video_detail task {task_id} failed: {e}", exc_info=True)
            task.status = "failed"
            task.error_msg = str(e)
        finally:
            task.updated_at = datetime.utcnow()
            await db.commit()


async def _run_comments(task_id: int, video_id: int):
    """Full-fetch all comments for a video."""
    async with AsyncSessionLocal() as db:
        task = await db.get(SyncTask, task_id)
        if not task:
            return
        task.status = "running"
        task.updated_at = datetime.utcnow()
        await db.commit()

        try:
            video = await db.get(Video, video_id)
            if not video:
                raise ValueError(f"Video {video_id} not found")

            from app.services.comment_service import fetch_and_store_comments

            async def _fetch_comments():
                await fetch_and_store_comments(db, video, force=True, full_fetch=True)
                return True  # signal success for _with_retry

            await _with_retry(_fetch_comments, max_retries=2, base_delay=20)
            await db.commit()

            task.status = "done"
            task.finished_at = datetime.utcnow()
            logger.info(f"[sync] comments task {task_id} done for video {video_id}")
        except Exception as e:
            logger.error(f"[sync] comments task {task_id} failed: {e}", exc_info=True)
            task.status = "failed"
            task.error_msg = str(e)
        finally:
            task.updated_at = datetime.utcnow()
            await db.commit()


async def _run_keyword_search(task_id: int, keyword_id: int):
    """Execute a keyword search using Playwright and persist results.

    target_id = search_keyword.id
    """
    async with AsyncSessionLocal() as db:
        task = await db.get(SyncTask, task_id)
        if not task:
            return
        task.status = "running"
        task.updated_at = datetime.utcnow()
        await db.commit()

        try:
            from app.models.search_keyword import SearchKeyword
            kw = await db.get(SearchKeyword, keyword_id)
            if not kw:
                raise ValueError(f"SearchKeyword {keyword_id} not found")

            from app.services.playwright_search_service import playwright_search_stream
            from app.services.search_persist_service import persist_search_results
            from app.services.discovery_analysis_service import analyze_snapshot
            from app.services.cookie_pool_service import (
                get_best_cookie_for_search_with_id,
                report_cookie_success,
                report_cookie_failure,
            )

            cookie_str, pool_cookie_id, _phone = await get_best_cookie_for_search_with_id(db)
            cookie_str = cookie_str or ""
            all_items = []

            # 读取时间范围过滤（search_publish_days → Douyin API publish_time）
            publish_time = getattr(kw, "search_publish_days", 0) or 0

            logger.info(f"[sync] keyword_search for '{kw.keyword}' starting (publish_time={publish_time})")
            async for page_data in playwright_search_stream(
                keyword=kw.keyword,
                cookie_str=cookie_str,
                max_pages=10,
                sort_type=0,
                publish_time=publish_time,
            ):
                if page_data.get("done"):
                    break
                if page_data.get("error"):
                    continue
                all_items.extend(page_data.get("items", []))

            if not all_items:
                if cookie_str:
                    await report_cookie_failure(db, cookie_str, task="search")
                    await db.commit()
                kw.last_searched_at = datetime.utcnow()
                kw.last_search_success = False
                kw.last_search_video_count = 0
                kw.last_search_author_count = 0
                await db.commit()
                task.status = "done"
                task.finished_at = datetime.utcnow()
                logger.info(f"[sync] keyword_search '{kw.keyword}' returned 0 results")
            else:
                if cookie_str:
                    await report_cookie_success(db, cookie_str, task="search")
                    await db.commit()

                snapshot = await persist_search_results(
                    db,
                    keyword_text=kw.keyword,
                    search_type=kw.search_type,
                    all_items=all_items,
                    keyword_id=kw.id,
                )
                await db.commit()

                try:
                    await analyze_snapshot(db, snapshot.id)
                    await db.commit()
                except Exception as ae:
                    logger.error(f"[sync] Analysis error for '{kw.keyword}': {ae}")

                task.status = "done"
                task.finished_at = datetime.utcnow()
                logger.info(f"[sync] keyword_search '{kw.keyword}' done, {len(all_items)} results")

        except Exception as e:
            logger.error(f"[sync] keyword_search task {task_id} failed: {e}", exc_info=True)
            task.status = "failed"
            task.error_msg = str(e)
        finally:
            task.updated_at = datetime.utcnow()
            await db.commit()


_RUNNERS = {
    "author_info": _run_author_info,
    "video_list": _run_video_list,
    "video_detail": _run_video_detail,
    "comments": _run_comments,
    "keyword_search": _run_keyword_search,
}


async def _dispatch(task_type: str, task_id: int, target_id: int):
    """No-op: enqueue_task already handles INSERT + NOTIFY in _create_task."""
    pass


# ─────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────

@router.post("/author/{author_id}/info")
async def trigger_author_info(author_id: int, db: AsyncSession = Depends(get_db)):
    """Trigger author info refresh."""
    author = await db.get(Author, author_id)
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")
    task_id = await _create_task(db, "author_info", author_id, author.nickname or str(author_id))
    await _dispatch("author_info", task_id, author_id)
    return {"task_id": task_id, "status": "pending"}


@router.post("/author/{author_id}/videos")
async def trigger_author_videos(author_id: int, db: AsyncSession = Depends(get_db)):
    """Trigger author video list refresh."""
    author = await db.get(Author, author_id)
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")
    task_id = await _create_task(db, "video_list", author_id, author.nickname or str(author_id))
    await _dispatch("video_list", task_id, author_id)
    return {"task_id": task_id, "status": "pending"}


@router.post("/video/{video_id}/detail")
async def trigger_video_detail(video_id: int, db: AsyncSession = Depends(get_db)):
    """Trigger video detail (engagement metrics) refresh."""
    video = await db.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    task_id = await _create_task(db, "video_detail", video_id, (video.desc or "")[:50] or video.aweme_id)
    await _dispatch("video_detail", task_id, video_id)
    return {"task_id": task_id, "status": "pending"}


@router.post("/video/{video_id}/comments")
async def trigger_video_comments(video_id: int, db: AsyncSession = Depends(get_db)):
    """Trigger full comment fetch for a video."""
    video = await db.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    task_id = await _create_task(db, "comments", video_id, (video.desc or "")[:50] or video.aweme_id)
    await _dispatch("comments", task_id, video_id)
    return {"task_id": task_id, "status": "pending"}


@router.post("/batch")
async def trigger_batch(
    items: List[BatchSyncItem] = Body(...),
    db: AsyncSession = Depends(get_db),
):
    """Batch trigger multiple sync tasks."""
    results = []
    for item in items:
        try:
            # Resolve target name
            target_name = str(item.target_id)
            if item.type in ("author_info", "video_list"):
                author = await db.get(Author, item.target_id)
                if author:
                    target_name = author.nickname or target_name
            elif item.type in ("video_detail", "comments"):
                video = await db.get(Video, item.target_id)
                if video:
                    target_name = (video.desc or "")[:50] or video.aweme_id

            task_id = await _create_task(db, item.type, item.target_id, target_name)
            await _dispatch(item.type, task_id, item.target_id)
            results.append({"task_id": task_id, "type": item.type, "target_id": item.target_id, "status": "pending"})
        except Exception as e:
            results.append({"type": item.type, "target_id": item.target_id, "error": str(e)})
    return {"results": results}


@router.get("/tasks")
async def list_tasks(
    status: Optional[str] = Query(None, description="Filter: pending/running/done/failed"),
    task_type: Optional[str] = Query(None, alias="type"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """List sync tasks with optional status/type filters."""
    stmt = select(SyncTask)
    if status:
        stmt = stmt.where(SyncTask.status == status)
    if task_type:
        stmt = stmt.where(SyncTask.task_type == task_type)
    stmt = stmt.order_by(SyncTask.created_at.desc())

    # Count total
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0

    # Paginate
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    tasks = (await db.execute(stmt)).scalars().all()

    # Status counts
    counts_stmt = select(SyncTask.status, func.count(SyncTask.id)).group_by(SyncTask.status)
    counts_result = (await db.execute(counts_stmt)).all()
    status_counts = {row[0]: row[1] for row in counts_result}

    def _fmt(dt) -> Optional[str]:
        return dt.isoformat() if dt else None

    return {
        "total": total,
        "page": page,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "status_counts": status_counts,
        "tasks": [
            {
                "id": t.id,
                "task_type": t.task_type,
                "source_type": t.source_type,
                "target_id": t.target_id,
                "target_name": t.target_name,
                "status": t.status,
                "error_msg": t.error_msg,
                "triggered_by": t.triggered_by,
                "created_at": _fmt(t.created_at),
                "updated_at": _fmt(t.updated_at),
                "finished_at": _fmt(t.finished_at),
            }
            for t in tasks
        ],
    }


@router.post("/tasks/{task_id}/retry")
async def retry_task(task_id: int, db: AsyncSession = Depends(get_db)):
    """Retry a failed (or any) task by resetting it to pending and re-dispatching."""
    task = await db.get(SyncTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    task.status = "pending"
    task.error_msg = ""
    task.updated_at = datetime.utcnow()
    task.finished_at = None
    await db.commit()

    await _dispatch(task.task_type, task.id, task.target_id)
    return {"task_id": task_id, "status": "pending"}


@router.delete("/tasks/clear-done")
async def clear_done_tasks(db: AsyncSession = Depends(get_db)):
    """Delete all tasks with status=done."""
    result = await db.execute(delete(SyncTask).where(SyncTask.status == "done"))
    await db.commit()
    return {"deleted": result.rowcount}


@router.delete("/tasks/clear-failed")
async def clear_failed_tasks(db: AsyncSession = Depends(get_db)):
    """Delete all tasks with status=failed."""
    result = await db.execute(delete(SyncTask).where(SyncTask.status == "failed"))
    await db.commit()
    return {"deleted": result.rowcount}


@router.post("/tasks/cancel-pending")
async def cancel_pending_tasks(
    task_type: Optional[str] = Query(None, description="author or comments"),
    db: AsyncSession = Depends(get_db),
):
    """Cancel (delete) pending tasks, optionally filtered by category."""
    # Map category to actual task_type values
    if task_type == "author":
        type_filter = SyncTask.task_type.in_(["author_info", "video_list", "video_detail"])
    elif task_type == "comments":
        type_filter = SyncTask.task_type == "comments"
    else:
        type_filter = None

    stmt = delete(SyncTask).where(SyncTask.status == "pending")
    if type_filter is not None:
        stmt = stmt.where(type_filter)
    result = await db.execute(stmt)
    await db.commit()
    return {"cancelled": result.rowcount}


class BatchDeleteRequest(BaseModel):
    task_ids: List[int]


@router.post("/tasks/batch-delete")
async def batch_delete_tasks(
    body: BatchDeleteRequest = Body(...),
    db: AsyncSession = Depends(get_db),
):
    """Delete specific tasks by their IDs."""
    if not body.task_ids:
        return {"deleted": 0}
    result = await db.execute(
        delete(SyncTask).where(SyncTask.id.in_(body.task_ids))
    )
    await db.commit()
    return {"deleted": result.rowcount}


# ─────────────────────────────────────────────
# Backfill strategy helpers
# ─────────────────────────────────────────────

def _author_strategy_query(strategy: str):
    """Return SQLAlchemy WHERE clause for author backfill strategy."""
    now = datetime.utcnow()
    if strategy == "missing_only":
        return or_(Author.aweme_count == 0, Author.follower_count == 0)
    elif strategy == "monitoring":
        return Author.is_monitoring == True
    elif strategy == "monitoring_missing":
        return and_(
            Author.is_monitoring == True,
            or_(Author.aweme_count == 0, Author.follower_count == 0),
        )
    elif strategy == "recent_7d":
        return Author.created_at > now - timedelta(days=7)
    elif strategy == "recent_30d":
        return Author.created_at > now - timedelta(days=30)
    elif strategy == "search_discovered":
        return Author.search_discovered == True
    else:  # "all"
        return None


class BackfillAuthorsRequest(BaseModel):
    strategy: str = "missing_only"
    limit: Optional[int] = None


class BackfillCommentsRequest(BaseModel):
    strategy: str = "hot_missing"
    limit: Optional[int] = 500
    comment_min: int = 0
    author_groups: Optional[List[str]] = None


@router.get("/backfill/stats")
async def backfill_stats(db: AsyncSession = Depends(get_db)):
    """Return per-strategy counts for the backfill panel."""
    now = datetime.utcnow()

    async def _count_authors(where_clause) -> int:
        stmt = select(func.count(Author.id))
        if where_clause is not None:
            stmt = stmt.where(where_clause)
        return (await db.execute(stmt)).scalar() or 0

    async def _count_videos_missing_comments(extra_where=None) -> int:
        """Videos with comment_count > 0 and never fetched."""
        from app.models.comment import Comment
        stmt = (
            select(func.count(distinct(Video.id)))
            .where(
                Video.comment_count > 0,
                Video.comments_fetched_at.is_(None),
            )
        )
        if extra_where is not None:
            stmt = stmt.where(extra_where)
        return (await db.execute(stmt)).scalar() or 0

    # Author strategy counts
    author_counts = {
        "missing_only": await _count_authors(
            or_(Author.aweme_count == 0, Author.follower_count == 0)
        ),
        "monitoring": await _count_authors(Author.is_monitoring == True),
        "monitoring_missing": await _count_authors(
            and_(
                Author.is_monitoring == True,
                or_(Author.aweme_count == 0, Author.follower_count == 0),
            )
        ),
        "recent_7d": await _count_authors(Author.created_at > now - timedelta(days=7)),
        "recent_30d": await _count_authors(Author.created_at > now - timedelta(days=30)),
        "search_discovered": await _count_authors(Author.search_discovered == True),
        "all": await _count_authors(None),
    }

    # Comment strategy counts (videos with comment_count > 0, never fetched)
    monitoring_video_filter = Video.author_id.in_(
        select(Author.id).where(Author.is_monitoring == True)
    )
    comment_counts = {
        "hot_missing": await _count_videos_missing_comments(),
        "monitoring_hot": await _count_videos_missing_comments(monitoring_video_filter),
        "monitoring_recent": await _count_videos_missing_comments(monitoring_video_filter),
        "newest_missing": await _count_videos_missing_comments(),
        "all_missing": await _count_videos_missing_comments(),
    }

    # Queue stats — global + per task_type breakdown
    queue_stmt = select(SyncTask.status, func.count(SyncTask.id)).group_by(SyncTask.status)
    queue_rows = (await db.execute(queue_stmt)).all()
    queue_map = {row[0]: row[1] for row in queue_rows}

    # Per-type queue breakdown (author vs comments)
    type_queue_stmt = (
        select(SyncTask.task_type, SyncTask.status, func.count(SyncTask.id))
        .group_by(SyncTask.task_type, SyncTask.status)
    )
    type_queue_rows = (await db.execute(type_queue_stmt)).all()
    # Build: { "author_info": {"pending":0,"running":0,...}, "comments": {...} }
    queue_by_type: dict = {}
    for ttype, tstatus, cnt in type_queue_rows:
        if ttype not in queue_by_type:
            queue_by_type[ttype] = {"pending": 0, "running": 0, "done": 0, "failed": 0}
        queue_by_type[ttype][tstatus] = cnt
    # Aggregate author-related types (author_info, video_list, video_detail)
    author_queue = {"pending": 0, "running": 0, "done": 0, "failed": 0}
    for atype in ("author_info", "video_list", "video_detail"):
        for st in author_queue:
            author_queue[st] += queue_by_type.get(atype, {}).get(st, 0)
    comment_queue = queue_by_type.get("comments", {"pending": 0, "running": 0, "done": 0, "failed": 0})

    # Distinct author groups
    groups_result = await db.execute(
        select(distinct(Author.group_name)).where(
            Author.group_name.isnot(None),
            Author.group_name != "",
            Author.group_name != "default",
        )
    )
    author_groups = sorted([row[0] for row in groups_result.all()])

    return {
        "authors": author_counts,
        "comments": comment_counts,
        "queue": {
            "pending": queue_map.get("pending", 0),
            "running": queue_map.get("running", 0),
            "done": queue_map.get("done", 0),
            "failed": queue_map.get("failed", 0),
        },
        "author_queue": author_queue,
        "comment_queue": comment_queue,
        "author_groups": author_groups,
    }


@router.post("/backfill/authors")
async def backfill_authors(
    body: BackfillAuthorsRequest = Body(...),
    db: AsyncSession = Depends(get_db),
):
    """Batch-enqueue author_info tasks based on strategy.

    Tasks are enqueued in batches to avoid overwhelming the crawler.
    """
    # Cookie health check: verify at least one usable cookie exists
    from app.config import get_cookie
    from app.services.cookie_pool_service import get_pool_stats
    pool_stats = await get_pool_stats(db)
    pool_size = pool_stats.get("monitor_available", 0)
    global_cookie = get_cookie()

    if pool_size == 0 and (not global_cookie or len(global_cookie) < 50):
        raise HTTPException(
            status_code=400,
            detail="Cookie未配置或已失效，请先在设置页面更新Cookie或添加Cookie池"
        )

    effective_pool = pool_size if pool_size > 0 else 1
    logger.info(f"[backfill] Starting author backfill with {effective_pool} cookie(s) available")

    where = _author_strategy_query(body.strategy)
    stmt = select(Author)
    if where is not None:
        stmt = stmt.where(where)
    if body.limit:
        stmt = stmt.limit(body.limit)

    authors = (await db.execute(stmt)).scalars().all()

    # Find already-active tasks to skip
    active_stmt = select(SyncTask.target_id).where(
        SyncTask.task_type == "author_info",
        SyncTask.status.in_(["pending", "running"]),
    )
    active_ids = set((await db.execute(active_stmt)).scalars().all())

    # Filter to only authors that need processing
    to_process = [a for a in authors if a.id not in active_ids]
    skipped = len(authors) - len(to_process)

    # Enqueue in batches to avoid queue flood
    queued = 0
    for i, author in enumerate(to_process):
        await _create_task(
            db, "author_info", author.id,
            target_name=author.nickname or str(author.id),
            priority=100, triggered_by="backfill",
        )
        queued += 1

        # Batch pacing: pause between batches to let the crawler breathe
        _bs, _bd = _get_backfill_config()
        if (i + 1) % _bs == 0 and i + 1 < len(to_process):
            await asyncio.sleep(_bd)

    return {
        "queued": queued,
        "skipped": skipped,
        "strategy": body.strategy,
        "cookie_pool_size": effective_pool,
    }


@router.post("/backfill/comments")
async def backfill_comments(
    body: BackfillCommentsRequest = Body(...),
    db: AsyncSession = Depends(get_db),
):
    """Batch-enqueue comment fetch tasks based on strategy."""
    # Cookie health check
    from app.config import get_cookie
    from app.services.cookie_pool_service import get_pool_stats
    pool_stats = await get_pool_stats(db)
    pool_size = pool_stats.get("monitor_available", 0)
    global_cookie = get_cookie()

    if pool_size == 0 and (not global_cookie or len(global_cookie) < 50):
        raise HTTPException(
            status_code=400,
            detail="Cookie未配置或已失效，请先在设置页面更新Cookie或添加Cookie池"
        )

    # Build base conditions: has comments, never fetched
    conditions = [
        Video.comment_count > 0,
        Video.comments_fetched_at.is_(None),
    ]
    if body.comment_min > 0:
        conditions.append(Video.comment_count >= body.comment_min)

    # Strategy-based author filter / ordering
    if body.strategy in ("monitoring_hot", "monitoring_recent"):
        conditions.append(
            Video.author_id.in_(
                select(Author.id).where(Author.is_monitoring == True)
            )
        )

    if body.author_groups:
        conditions.append(
            Video.author_id.in_(
                select(Author.id).where(Author.group_name.in_(body.author_groups))
            )
        )

    stmt = select(Video).where(*conditions)

    # Ordering
    if body.strategy == "monitoring_recent":
        stmt = stmt.order_by(Video.publish_time.desc().nullslast())
    else:
        stmt = stmt.order_by(Video.comment_count.desc())

    if body.limit:
        stmt = stmt.limit(body.limit)

    videos = (await db.execute(stmt)).scalars().all()

    # Find already-active tasks
    active_stmt = select(SyncTask.target_id).where(
        SyncTask.task_type == "comments",
        SyncTask.status.in_(["pending", "running"]),
    )
    active_ids = set((await db.execute(active_stmt)).scalars().all())

    to_process = [v for v in videos if v.id not in active_ids]
    skipped = len(videos) - len(to_process)

    queued = 0
    for i, video in enumerate(to_process):
        await _create_task(
            db, "comments", video.id,
            target_name=(video.desc or "")[:50] or video.aweme_id,
            priority=100, triggered_by="backfill",
        )
        queued += 1

        # Batch pacing
        _bs, _bd = _get_backfill_config()
        if (i + 1) % _bs == 0 and i + 1 < len(to_process):
            await asyncio.sleep(_bd)

    return {
        "queued": queued,
        "skipped": skipped,
        "strategy": body.strategy,
        "cookie_pool_size": pool_size if pool_size > 0 else 1,
    }
