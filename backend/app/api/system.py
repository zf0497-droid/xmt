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
    from app.services.search_throttle import throttle
    from app.services.pipeline_service import get_auto_config, list_pipelines
    from app.database import engine
    from app.models.sync_task import SyncTask
    from sqlalchemy import text

    # Check PostgreSQL
    db_status = {"status": "unknown", "message": ""}
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_status = {"status": "ok", "message": "PostgreSQL connected"}
    except Exception as e:
        db_status = {"status": "error", "message": str(e)}

    # Task queue status
    queue_status = {"status": "ok", "pending": 0, "running": 0}
    try:
        async with AsyncSessionLocal() as db:
            pending = (await db.execute(
                select(func.count(SyncTask.id)).where(SyncTask.status == "pending")
            )).scalar() or 0
            running = (await db.execute(
                select(func.count(SyncTask.id)).where(SyncTask.status == "running")
            )).scalar() or 0
            queue_status = {"status": "ok", "pending": pending, "running": running}
    except Exception as e:
        queue_status = {"status": "error", "message": str(e)[:100]}

    # Auto-pipeline status
    auto_config = get_auto_config()
    pipelines = await list_pipelines()
    active_pipeline = next(
        (p for p in pipelines if p["status"] in ("running", "paused")), None
    )

    return {
        "tasks": [],
        "throttle": throttle.status(),
        "database": db_status,
        "backfill": dict(_backfill_progress),
        "queue": queue_status,
        "auto_pipeline": {
            "enabled": auto_config.get("auto_enabled", False),
            "interval_minutes": auto_config.get("auto_interval_minutes", 30),
            "active_pipeline": active_pipeline,
        },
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


@router.get("/circuit-breaker")
async def circuit_breaker_status():
    """返回熔断器状态、失败率、剩余冷却时间。"""
    from app.services.rate_limiter_service import get_circuit_breaker, get_rate_limiter
    cb = get_circuit_breaker()
    limiter = get_rate_limiter()
    return {
        "circuit_breaker": cb.get_status(),
        "rate_limiter": limiter.get_stats(),
    }


@router.post("/circuit-breaker/reset")
async def reset_circuit_breaker():
    """手动重置熔断器到 CLOSED 状态。"""
    from app.services.rate_limiter_service import get_circuit_breaker, CircuitState
    cb = get_circuit_breaker()
    cb.state = CircuitState.CLOSED
    cb._consecutive_failures = 0
    cb._consecutive_probe_successes = 0
    cb._current_open_duration = cb.base_open_duration
    cb._results.clear()
    return {"status": "ok", "message": "熔断器已重置"}


@router.post("/scan-zero-values")
async def scan_zero_values():
    """Scan and enqueue retry tasks for zero-value data."""
    from app.services.zero_value_scanner import scan_and_retry_zero_value_data
    async with AsyncSessionLocal() as db:
        result = await scan_and_retry_zero_value_data(db)
    return result
