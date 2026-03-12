"""System status API — exposes running tasks, throttle state, and health for the global status bar."""

import asyncio
from fastapi import APIRouter, BackgroundTasks
from sqlalchemy import select, func, or_

from app.database import AsyncSessionLocal
from app.models.author import Author
from app.models.video import Video

router = APIRouter(prefix="/api/system", tags=["system"])

# Track backfill progress globally
_backfill_progress = {"running": False, "done": 0, "total": 0, "current": ""}


@router.get("/status")
async def system_status():
    import redis
    from app.config import settings
    from app.services.scheduler_service import get_running_tasks, get_scheduler_status
    from app.services.search_throttle import throttle
    from app.core.arq_tasks import get_arq_pool

    # Check Redis
    redis_status = {"status": "unknown", "message": ""}
    try:
        r = redis.Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT, db=settings.REDIS_DB)
        r.ping()
        redis_status = {"status": "ok", "message": "Connected"}
    except Exception as e:
        redis_status = {"status": "error", "message": str(e)}

    # Check ARQ Worker status
    arq_status = {"status": "unknown", "jobs": [], "queue_length": 0}
    try:
        pool = await get_arq_pool()
        # Get queue length
        queue_length = await pool.zcard("arq:queue")

        # Get in-progress jobs
        in_progress_keys = await pool.keys("arq:job:*")
        jobs = []
        for key in in_progress_keys[:10]:  # Limit to 10 jobs
            job_data = await pool.get(key)
            if job_data:
                import json
                try:
                    job_info = json.loads(job_data)
                    jobs.append({
                        "function": job_info.get("function", "unknown"),
                        "enqueue_time": job_info.get("enqueue_time"),
                        "job_id": key.decode().split(":")[-1] if isinstance(key, bytes) else key.split(":")[-1]
                    })
                except:
                    pass

        arq_status = {
            "status": "ok" if queue_length >= 0 else "error",
            "jobs": jobs,
            "queue_length": queue_length,
            "active_jobs": len(jobs)
        }
    except Exception as e:
        arq_status = {"status": "error", "message": str(e)[:100], "jobs": [], "queue_length": 0}

    return {
        "tasks": get_running_tasks(),
        "scheduler": get_scheduler_status(),
        "throttle": throttle.status(),
        "redis": redis_status,
        "backfill": dict(_backfill_progress),
        "arq": arq_status,
    }


@router.post("/reset-throttle")
async def reset_throttle():
    """Force reset all search throttle locks."""
    from app.services.search_throttle import throttle
    throttle.force_reset()
    return {"status": "ok", "message": "All search locks released"}


@router.get("/data-progress")
async def data_progress():
    """Return counts of authors/videos needing data updates."""
    async with AsyncSessionLocal() as db:
        authors_incomplete = (await db.execute(
            select(func.count()).select_from(Author).where(Author.follower_count == 0)
        )).scalar() or 0
        authors_total = (await db.execute(
            select(func.count()).select_from(Author)
        )).scalar() or 0

        return {
            "authors_incomplete": authors_incomplete,
            "authors_total": authors_total,
            "authors_complete": authors_total - authors_incomplete,
            "backfill": dict(_backfill_progress),
        }


@router.post("/backfill-now")
async def trigger_backfill():
    """Manually trigger author data backfill."""
    if _backfill_progress["running"]:
        return {"status": "already_running", "progress": dict(_backfill_progress)}

    asyncio.create_task(_run_full_backfill())
    return {"status": "started"}


async def _run_full_backfill():
    """Backfill all authors with follower_count=0."""
    import logging
    from app.core.crawler import fetch_author_info
    from app.services.entity_ssot_service import upsert_author_ssot

    logger = logging.getLogger(__name__)
    _backfill_progress["running"] = True
    _backfill_progress["done"] = 0

    try:
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(Author).where(Author.follower_count == 0)
            )
            authors = list(result.scalars().all())
            _backfill_progress["total"] = len(authors)

            for i, author in enumerate(authors):
                _backfill_progress["done"] = i
                _backfill_progress["current"] = author.nickname or author.sec_uid[:12]
                try:
                    info = await fetch_author_info(author.sec_uid)
                    if info and info.get("nickname"):
                        await upsert_author_ssot(
                            db,
                            sec_uid=author.sec_uid,
                            nickname=info["nickname"],
                            avatar_url=info.get("avatar_url", "") or "",
                            signature=info.get("signature", "") or "",
                            unique_id=info.get("unique_id", "") or "",
                            follower_count=info.get("follower_count", 0) or 0,
                            following_count=info.get("following_count", 0) or 0,
                            aweme_count=info.get("aweme_count", 0) or 0,
                            total_favorited=info.get("total_favorited", 0) or 0,
                        )
                        await db.commit()
                        logger.info(f"[Backfill] {i+1}/{len(authors)} Updated {author.nickname}")
                except Exception as e:
                    logger.error(f"[Backfill] Failed {author.nickname}: {e}")
                await asyncio.sleep(2)  # Rate limit

            _backfill_progress["done"] = len(authors)
            _backfill_progress["current"] = ""
    finally:
        _backfill_progress["running"] = False


@router.post("/scan-zero-values")
async def scan_zero_values():
    """Scan and enqueue retry tasks for zero-value data."""
    from app.services.zero_value_scanner import scan_and_retry_zero_value_data
    async with AsyncSessionLocal() as db:
        result = await scan_and_retry_zero_value_data(db)
    return result
