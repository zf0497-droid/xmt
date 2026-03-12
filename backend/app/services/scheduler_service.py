"""Scheduler service for periodic monitoring."""

import logging
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models.author import Author
from app.models.video import Video
from app.core.crawler import fetch_all_author_videos, fetch_video_detail
from app.services.entity_ssot_service import upsert_author_ssot, upsert_video_ssot
from app.services.video_service import record_metrics_snapshot
from app.services.viral_service import update_viral_scores_for_author
from app.services.notification_service import emit_notification

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════
# Running tasks tracker (read by /api/system/status)
# ═══════════════════════════════════════════════════════════════════════════

import time as _time

_running_tasks: dict[str, dict] = {}


def _task_start(task_id: str, task_type: str, detail: str = ""):
    _running_tasks[task_id] = {
        "type": task_type,
        "detail": detail,
        "started_at": _time.time(),
    }


def _task_update(task_id: str, detail: str):
    if task_id in _running_tasks:
        _running_tasks[task_id]["detail"] = detail


def _task_end(task_id: str):
    _running_tasks.pop(task_id, None)


def get_running_tasks() -> list[dict]:
    now = _time.time()
    return [
        {
            "type": t["type"],
            "detail": t["detail"],
            "elapsed_seconds": round(now - t["started_at"]),
        }
        for t in _running_tasks.values()
    ]


# ═══════════════════════════════════════════════════════════════════════════
# Demand scoring injection helper
# ═══════════════════════════════════════════════════════════════════════════

async def _inject_demand_scoring(db, video_ids: list[int], source: str = "monitor"):
    """Create recommendations for quality-evaluated videos.

    Uses the new evaluation system: only videos with is_quality_work=True
    become pending recommendations.
    """
    if not video_ids:
        return

    try:
        from app.services.demand_profile_service import get_active_profile
        from app.services.demand_scoring_service import create_recommendations_from_quality

        profile = await get_active_profile(db)
        if not profile:
            return

        result = await create_recommendations_from_quality(db, profile, video_ids)
        if result["recommended"] > 0:
            logger.info(
                f"[DemandScoring/{source}] Recommended {result['recommended']} videos, "
                f"new_pending={result['new_pending']}, updated={result['updated']}"
            )

            if result["new_pending"] >= 1:
                await emit_notification(
                    db,
                    type="recommendation",
                    title="发现新推荐内容",
                    message=f"系统发现 {result['new_pending']} 条符合需求的优质内容，请前往驾驶舱审核",
                    level="info",
                    link_url="/?tab=recommend",
                )

    except Exception as e:
        logger.error(f"[DemandScoring/{source}] Error: {e}")


async def _inject_new_work_recommendations(db, new_videos: list, author: Author):
    """Create immediate 'new_work' recommendations for every new video from monitored authors."""
    from app.models.recommendation import Recommendation
    from app.services.demand_profile_service import get_active_profile

    try:
        profile = await get_active_profile(db)
        if not profile:
            logger.warning("[NewWork] No active demand profile, skipping new_work recommendations")
            return

        created = 0
        for video in new_videos:
            existing = await db.execute(
                select(Recommendation).where(
                    Recommendation.video_id == video.id,
                    Recommendation.demand_profile_id == profile.id,
                    Recommendation.source == "new_work",
                )
            )
            if existing.scalar_one_or_none():
                continue

            rec = Recommendation(
                video_id=video.id,
                demand_profile_id=profile.id,
                source="new_work",
                status="pending",
                composite_score=0,
                confidence="low",
                reason=f"监控作者 @{author.nickname} 的新作品",
            )
            db.add(rec)
            created += 1

        if created > 0:
            await db.commit()
            logger.info(f"[NewWork] Created {created} new_work recommendations for @{author.nickname}")
            await emit_notification(
                db,
                type="new_work",
                title="监控作者发布新作品",
                message=f"@{author.nickname} 发布了 {created} 个新作品，已加入作品推荐",
                level="info",
                link_url="/?tab=recommend",
                author_id=author.id,
            )
            await db.commit()

    except Exception as e:
        logger.error(f"[NewWork] Error creating new_work recommendations: {e}")


async def _backfill_new_work_recommendations_job():
    """Backfill new_work recommendations for today's videos from monitored authors.

    Runs periodically and at startup to catch videos that were added to DB
    before the new_work recommendation feature was deployed, or detected
    between scheduler cycles.
    """
    from app.models.recommendation import Recommendation
    from app.services.demand_profile_service import get_active_profile
    from datetime import timedelta

    logger.info("[NewWorkBackfill] Starting backfill check")

    try:
        async with AsyncSessionLocal() as db:
            profile = await get_active_profile(db)
            if not profile:
                logger.warning("[NewWorkBackfill] No active demand profile")
                return

            utc_now = datetime.utcnow()
            beijing_now = utc_now + timedelta(hours=8)
            beijing_midnight_utc = beijing_now.replace(
                hour=0, minute=0, second=0, microsecond=0
            ) - timedelta(hours=8)

            result = await db.execute(
                select(Video, Author)
                .join(Author, Video.author_id == Author.id)
                .where(
                    Video.author_id != None,
                    Video.publish_time >= beijing_midnight_utc,
                )
                .order_by(Video.publish_time.desc())
            )
            rows = result.all()

            created = 0
            for video, author in rows:
                existing = await db.execute(
                    select(Recommendation.id).where(
                        Recommendation.video_id == video.id,
                        Recommendation.demand_profile_id == profile.id,
                        Recommendation.source == "new_work",
                    )
                )
                if existing.scalar_one_or_none():
                    continue

                rec = Recommendation(
                    video_id=video.id,
                    demand_profile_id=profile.id,
                    source="new_work",
                    status="pending",
                    composite_score=0,
                    confidence="low",
                    reason=f"监控作者 @{author.nickname} 的新作品",
                )
                db.add(rec)
                created += 1

            if created > 0:
                await db.commit()
                logger.info(f"[NewWorkBackfill] Created {created} new_work recommendations")
                await emit_notification(
                    db,
                    type="new_work",
                    title="监控作者今日新作品",
                    message=f"发现 {created} 个今日新作品，已加入作品推荐",
                    level="info",
                    link_url="/?tab=recommend",
                )
                await db.commit()
            else:
                logger.info("[NewWorkBackfill] No new videos to backfill")

    except Exception as e:
        logger.error(f"[NewWorkBackfill] Error: {e}")


def _compute_adaptive_interval(author: Author) -> int:
    """Compute the next check interval (minutes).

    Priority: author override > global adaptive (lifecycle-based).

    If the author has a custom check_interval_minutes set (and it differs from
    the legacy default of 60), that value takes precedence.  Otherwise the
    global three-stage adaptive strategy is used:

      - New   (< monitor_new_video_hours):   monitor_new_interval_minutes    (default 30)
      - Growth (< monitor_growth_hours):     monitor_growth_interval_minutes  (default 240)
      - Stable (>= monitor_growth_hours):    monitor_stable_interval_minutes  (default 1440)
      - Unknown (newest_video_at is NULL):   growth interval (conservative)

    Failed authors get exponential backoff: interval * min(2^fail_count, 8).
    """
    from app.config import settings as app_settings

    custom = author.check_interval_minutes
    if custom and custom > 0 and custom != 60:
        base = custom
    elif getattr(author, 'newest_video_at', None):
        now = datetime.utcnow()
        hours_since = (now - author.newest_video_at).total_seconds() / 3600
        if hours_since < app_settings.monitor_new_video_hours:
            base = app_settings.monitor_new_interval_minutes
        elif hours_since < app_settings.monitor_growth_hours:
            base = app_settings.monitor_growth_interval_minutes
        else:
            base = app_settings.monitor_stable_interval_minutes
    else:
        base = app_settings.monitor_growth_interval_minutes

    fail_count = getattr(author, "consecutive_fail_count", 0) or 0
    if fail_count > 0:
        base *= min(2 ** fail_count, 8)

    return base


scheduler = AsyncIOScheduler()
_is_running = False


async def start_scheduler():
    """Start the monitoring scheduler."""
    global _is_running
    if _is_running:
        return

    # Add the main monitoring job (author-level)
    scheduler.add_job(
        _monitor_job,
        IntervalTrigger(minutes=5),  # Check every 5 min which authors need updating
        id="monitor_main",
        replace_existing=True,
    )

    # Lightweight sniff: detect new publications early (profile API only)
    from app.config import settings as _cfg
    scheduler.add_job(
        _sniff_new_videos_job,
        IntervalTrigger(minutes=max(_cfg.monitor_sniff_interval_minutes, 10)),
        id="sniff_new_videos",
        replace_existing=True,
    )

    # Add independent video monitoring job
    scheduler.add_job(
        _video_monitor_job,
        IntervalTrigger(minutes=5),  # Check every 5 min which videos need independent refresh
        id="monitor_videos",
        replace_existing=True,
    )

    # Keyword search dispatcher — checks every 5 min, throttle handles pacing
    scheduler.add_job(
        _keyword_search_job,
        IntervalTrigger(minutes=5),
        id="keyword_search",
        replace_existing=True,
    )

    # Add self-learning job (analyze feedback and adjust weights)
    scheduler.add_job(
        _learning_job,
        IntervalTrigger(hours=6),  # Run every 6 hours
        id="learning_cycle",
        replace_existing=True,
    )

    # Add author demand-match scoring job
    scheduler.add_job(
        _author_demand_match_job,
        IntervalTrigger(hours=2),  # Re-evaluate discovered authors every 2 hours
        id="author_demand_match",
        replace_existing=True,
    )

    # Add periodic re-filter job for existing authors
    scheduler.add_job(
        _periodic_refilter_job,
        IntervalTrigger(hours=6),
        id="periodic_refilter",
        replace_existing=True,
    )

    # Add smart re-evaluation job (dynamic frequency based on author activity)
    scheduler.add_job(
        _smart_reeval_job,
        IntervalTrigger(hours=12),
        id="smart_reeval",
        replace_existing=True,
    )

    scheduler.add_job(
        _backfill_incomplete_authors_job,
        IntervalTrigger(hours=1),
        id="backfill_authors",
        replace_existing=True,
    )

    scheduler.add_job(
        _backfill_new_work_recommendations_job,
        IntervalTrigger(minutes=30),
        id="backfill_new_work",
        replace_existing=True,
    )

    scheduler.start()
    _is_running = True
    logger.info("Monitoring scheduler started")

    import asyncio
    asyncio.create_task(_backfill_incomplete_authors_job())
    asyncio.create_task(_backfill_new_work_recommendations_job())


async def stop_scheduler():
    """Stop the monitoring scheduler."""
    global _is_running
    if scheduler.running:
        scheduler.shutdown(wait=False)
    _is_running = False
    logger.info("Monitoring scheduler stopped")


def get_scheduler_status() -> dict:
    """Get current scheduler status."""
    return {
        "is_running": _is_running,
        "jobs": len(scheduler.get_jobs()) if _is_running else 0,
    }


async def _monitor_job():
    """Main monitoring job — adaptive frequency based on each author's video lifecycle.

    Each author is processed in its own session to minimize write-lock hold time.
    Interval is determined by _compute_adaptive_interval (new/growth/stable phases).
    """
    logger.info("Running monitor check cycle")
    _task_start("monitor_main", "author_monitor", "检查作者更新")
    try:
        due_ids: list[tuple[int, str, str, int]] = []
        async with AsyncSessionLocal() as db:
            try:
                result = await db.execute(
                    select(Author).where(Author.is_monitoring == True)
                )
                authors = list(result.scalars().all())

                now = datetime.utcnow()
                for a in authors:
                    interval = _compute_adaptive_interval(a)
                    if not a.last_check_at or (now - a.last_check_at).total_seconds() / 60 >= interval:
                        due_ids.append((a.id, a.sec_uid, a.nickname, interval))
            except Exception as e:
                logger.error(f"Monitor job error: {e}")

        if due_ids:
            logger.info(f"[Monitor] {len(due_ids)} authors due this cycle")
        _task_update("monitor_main", f"检查作者更新 0/{len(due_ids)}")

        for idx, (author_id, sec_uid, nickname, interval) in enumerate(due_ids, 1):
            _task_update("monitor_main", f"检查 {nickname} ({idx}/{len(due_ids)}) [interval={interval}min]")
            logger.info(f"Checking author: {nickname} ({sec_uid}) [adaptive interval={interval}min]")
            async with AsyncSessionLocal() as db:
                try:
                    author = await db.get(Author, author_id)
                    if author:
                        await _check_author(db, author)
                except Exception as e:
                    logger.error(f"Error processing author {nickname}: {e}")
    finally:
        _task_end("monitor_main")


async def _sniff_new_videos_job():
    """Lightweight sniff — detect new publications via a single profile API call per author.

    Compares the live aweme_count with the stored value.  When an increase is
    detected the author's last_check_at is reset so the next _monitor_job cycle
    picks it up immediately for a full check.

    Cost: ~1 HTTP request per monitored author, no video fetching / LLM / comments.
    """
    from app.core.crawler import fetch_author_aweme_count
    from app.services.cookie_pool_service import get_best_cookie_for_monitor
    import asyncio

    logger.info("Running new-video sniff cycle")
    _task_start("sniff_new", "sniff", "嗅探新作品")
    triggered: list[str] = []
    try:
        authors_info: list[tuple[int, str, str, int]] = []
        async with AsyncSessionLocal() as db:
            try:
                result = await db.execute(
                    select(
                        Author.id, Author.sec_uid, Author.nickname, Author.aweme_count,
                    ).where(Author.is_monitoring == True)
                )
                authors_info = list(result.all())
            except Exception as e:
                logger.error(f"Sniff job query error: {e}")

        if not authors_info:
            return

        _task_update("sniff_new", f"嗅探 0/{len(authors_info)} 位作者")

        for idx, (author_id, sec_uid, nickname, stored_count) in enumerate(authors_info, 1):
            _task_update("sniff_new", f"嗅探 {nickname} ({idx}/{len(authors_info)})")
            try:
                async with AsyncSessionLocal() as db:
                    cookie = await get_best_cookie_for_monitor(db)
                live_count = await fetch_author_aweme_count(sec_uid, cookie_str=cookie)
                if live_count is None:
                    continue

                stored = stored_count or 0
                if live_count > stored:
                    logger.info(
                        f"[Sniff] {nickname}: aweme_count {stored} -> {live_count} "
                        f"(+{live_count - stored}), triggering full check"
                    )
                    async with AsyncSessionLocal() as db:
                        author = await db.get(Author, author_id)
                        if author:
                            await upsert_author_ssot(
                                db,
                                sec_uid=author.sec_uid,
                                aweme_count=live_count,
                                last_check_at=None,
                            )
                            await db.commit()
                    triggered.append(nickname)
                else:
                    async with AsyncSessionLocal() as db:
                        author = await db.get(Author, author_id)
                        if author and author.aweme_count != live_count:
                            await upsert_author_ssot(
                                db,
                                sec_uid=author.sec_uid,
                                aweme_count=live_count,
                            )
                            await db.commit()

                await asyncio.sleep(1)
            except Exception as e:
                logger.error(f"Sniff error for {nickname}: {e}")

        if triggered:
            logger.info(f"[Sniff] Triggered full check for: {', '.join(triggered)}")
        else:
            logger.info(f"[Sniff] No new publications detected ({len(authors_info)} authors checked)")
    finally:
        _task_end("sniff_new")


async def _check_author(db, author: Author):
    """Check a single author for new/updated videos with adaptive behaviour.

    Always: fetch videos, update metrics, viral scoring, comment collection.
    Only when new videos found: demand scoring + tier3 auto-analysis (LLM-heavy).
    On failure: increment consecutive_fail_count for exponential backoff.
    """
    try:
        from app.services.cookie_pool_service import get_best_cookie_for_monitor
        monitor_cookie = await get_best_cookie_for_monitor(db)
        videos_data = await fetch_all_author_videos(
            author.sec_uid, max_pages=2, cookie_str=monitor_cookie,
        )

        new_videos = []
        for vd in videos_data:
            aweme_id = vd.get("aweme_id", "")
            if not aweme_id:
                continue
            existed = bool(
                (
                    await db.execute(select(Video.id).where(Video.aweme_id == aweme_id))
                ).scalar_one_or_none()
            )

            video = await upsert_video_ssot(
                db,
                aweme_id=aweme_id,
                author_id=author.id,
                desc=vd.get("desc", ""),
                cover_url=vd.get("cover_url", ""),
                video_url=vd.get("video_url", ""),
                duration=vd.get("duration", 0),
                digg_count=vd.get("digg_count", 0),
                comment_count=vd.get("comment_count", 0),
                share_count=vd.get("share_count", 0),
                collect_count=vd.get("collect_count", 0),
                play_count=vd.get("play_count", 0),
                subtitle_url=vd.get("subtitle_url", ""),
                publish_time=vd.get("publish_time"),
            )
            await record_metrics_snapshot(db, video)
            if not existed:
                new_videos.append(video)

                desc_short = (vd.get("desc", "") or "")[:50]
                await emit_notification(
                    db,
                    type="new_video",
                    title="新作品上线",
                    message=f"@{author.nickname} 发布了新视频「{desc_short}」",
                    level="info",
                    author_id=author.id,
                    video_id=video.id,
                    link_url=f"/videos/{video.id}",
                    cover_url=vd.get("cover_url", ""),
                )

        await db.commit()

        # ── Immediately create "new_work" recommendations for new videos ──
        if new_videos:
            await _inject_new_work_recommendations(db, new_videos, author)

        # ── Update newest_video_at from author's videos ──
        newest_q = await db.execute(
            select(Video.publish_time)
            .where(Video.author_id == author.id, Video.publish_time != None)
            .order_by(Video.publish_time.desc())
            .limit(1)
        )
        newest_pt = newest_q.scalar_one_or_none()
        if newest_pt:
            await upsert_author_ssot(
                db,
                sec_uid=author.sec_uid,
                newest_video_at=newest_pt,
            )

        # Viral scoring (local computation, always run)
        await update_viral_scores_for_author(db, author.id)
        await db.commit()

        # Viral promotion / anomaly detection (always run)
        result = await db.execute(
            select(Video).where(Video.author_id == author.id)
            .order_by(Video.publish_time.desc()).limit(30)
        )
        all_videos = list(result.scalars().all())

        _LEVEL_RANK = {"normal": 0, "rising": 1, "hot": 2, "viral": 3, "super_viral": 4}
        _LEVEL_LABEL = {"rising": "上升", "hot": "热门", "viral": "爆款", "super_viral": "超级爆款"}

        for v in all_videos:
            old_level_str = getattr(v, "_old_viral_level", None)
            if old_level_str is None:
                continue
            new_rank = _LEVEL_RANK.get(v.viral_level, 0)
            old_rank = _LEVEL_RANK.get(old_level_str, 0)
            if new_rank > old_rank and new_rank >= 2:
                desc_short = (v.desc or "")[:50]
                await emit_notification(
                    db,
                    type="viral_promotion",
                    title=f"作品晋级{_LEVEL_LABEL.get(v.viral_level, v.viral_level)}",
                    message=f"@{author.nickname}「{desc_short}」评分升至 {v.viral_score:.0f} 分",
                    level="success",
                    author_id=author.id,
                    video_id=v.id,
                    link_url=f"/videos/{v.id}",
                    cover_url=v.cover_url or "",
                )

            if v.anomaly_flag and v.anomaly_flag != "none":
                if v.anomaly_flag == "breakout_hit":
                    desc_short = (v.desc or "")[:50]
                    await emit_notification(
                        db,
                        type="anomaly_alert",
                        title="重点推荐: 数据突破",
                        message=f"@{author.nickname}「{desc_short}」数据远超作者均值，值得重点关注!",
                        level="success",
                        author_id=author.id,
                        video_id=v.id,
                        link_url=f"/videos/{v.id}",
                        cover_url=v.cover_url or "",
                    )
                elif v.anomaly_flag == "traffic_drop":
                    desc_short = (v.desc or "")[:50]
                    await emit_notification(
                        db,
                        type="anomaly_alert",
                        title="流量预警: 数据骤降",
                        message=f"@{author.nickname}「{desc_short}」检测到流量骤降",
                        level="warning",
                        author_id=author.id,
                        video_id=v.id,
                        link_url=f"/videos/{v.id}",
                        cover_url=v.cover_url or "",
                    )

        await db.commit()

        # ── LLM-heavy operations: only when new videos found ──
        if new_videos:
            all_video_ids = list({v.id for v in all_videos if v.id} | {v.id for v in new_videos if v.id})
            await _inject_demand_scoring(db, all_video_ids, source=f"author/{author.nickname}")
        else:
            logger.info(f"[Monitor] {author.nickname}: no new videos, skipping LLM scoring")

        # Success — reset fail count
        await upsert_author_ssot(
            db,
            sec_uid=author.sec_uid,
            consecutive_fail_count=0,
            last_check_at=datetime.utcnow(),
        )
        await db.commit()

        next_interval = _compute_adaptive_interval(author)
        logger.info(
            f"Finished checking {author.nickname}: {len(new_videos)} new, "
            f"next check in ~{next_interval}min"
        )

    except Exception as e:
        logger.error(f"Error checking author {author.nickname}: {e}")

        try:
            await db.rollback()
            author = await db.get(Author, author.id)
            if author:
                await upsert_author_ssot(
                    db,
                    sec_uid=author.sec_uid,
                    consecutive_fail_count=(author.consecutive_fail_count or 0) + 1,
                    last_check_at=datetime.utcnow(),
                )
                await emit_notification(
                    db,
                    type="system_error",
                    title="抓取失败",
                    message=f"检查 @{author.nickname} 时出错: {str(e)[:100]}",
                    level="error",
                    author_id=author.id,
                )
                await db.commit()
                logger.info(
                    f"[Monitor] {author.nickname} fail_count={author.consecutive_fail_count}, "
                    f"next backoff interval={_compute_adaptive_interval(author)}min"
                )
        except Exception:
            pass


async def _video_monitor_job():
    """Independent video monitoring job - refreshes metrics for individually tracked videos."""
    logger.info("Running video monitor check cycle")
    _task_start("video_monitor", "video_monitor", "检查视频更新")
    try:
        due_ids: list[tuple[int, str, str]] = []
        async with AsyncSessionLocal() as db:
            try:
                result = await db.execute(
                    select(Video).where(Video.independent_monitor == True)
                )
                videos = list(result.scalars().all())

                now = datetime.utcnow()
                due_ids = [
                    (v.id, v.aweme_id, (v.desc or "")[:30])
                    for v in videos
                    if not v.last_monitored_at
                    or (now - v.last_monitored_at).total_seconds() / 60
                    >= (v.monitor_interval_minutes or 30)
                ]
            except Exception as e:
                logger.error(f"Video monitor job error: {e}")

        for idx, (vid_id, aweme_id, desc_short) in enumerate(due_ids, 1):
            _task_update("video_monitor", f"刷新视频 {idx}/{len(due_ids)}")
            logger.info(f"Independent monitoring video: {aweme_id} ({desc_short})")
            async with AsyncSessionLocal() as db:
                try:
                    video = await db.get(Video, vid_id)
                    if video:
                        await _check_single_video(db, video)
                except Exception as e:
                    logger.error(f"Video monitor error for {aweme_id}: {e}")
    finally:
        _task_end("video_monitor")


async def _check_single_video(db, video: Video):
    """Refresh metrics for a single independently monitored video."""
    try:
        detail = await fetch_video_detail(video.aweme_id)
        if not detail:
            logger.warning(f"Could not fetch detail for video {video.aweme_id}")
            return

        # SSOT write-back for latest metrics + URLs from monitor detail
        video = await upsert_video_ssot(
            db,
            aweme_id=video.aweme_id,
            author_id=video.author_id,
            cover_url=detail.get("cover_url", "") or "",
            video_url=detail.get("video_url", "") or "",
            subtitle_url=detail.get("subtitle_url", "") or "",
            digg_count=detail.get("digg_count", video.digg_count) or 0,
            comment_count=detail.get("comment_count", video.comment_count) or 0,
            share_count=detail.get("share_count", video.share_count) or 0,
            collect_count=detail.get("collect_count", video.collect_count) or 0,
            play_count=detail.get("play_count", video.play_count) or 0,
        )
        video = await upsert_video_ssot(
            db,
            aweme_id=video.aweme_id,
            author_id=video.author_id,
            last_monitored_at=datetime.utcnow(),
        )

        # Record metrics snapshot
        await record_metrics_snapshot(db, video)

        # Recalculate viral score
        from app.services.viral_service import calculate_viral_score
        import json
        scoring = await calculate_viral_score(db, video)
        video = await upsert_video_ssot(
            db,
            aweme_id=video.aweme_id,
            author_id=video.author_id,
            viral_score=scoring["viral_score"],
            viral_level=scoring["viral_level"],
            anomaly_flag=scoring["anomaly_flag"],
            score_detail=json.dumps(scoring["score_breakdown"], ensure_ascii=False),
            score_updated_at=datetime.utcnow(),
        )

        await db.commit()
        logger.info(f"Video {video.aweme_id} metrics updated (score={scoring['viral_score']})")

    except Exception as e:
        logger.error(f"Error monitoring video {video.aweme_id}: {e}")
        await db.rollback()


_KEYWORD_BATCH_CAP = 5
_KEYWORD_ACQUIRE_TIMEOUT = 180.0


async def _keyword_search_job():
    """Scheduled keyword search job — searches due keywords with global throttle.

    Improvements over naive loop:
      1. Priority queue: most overdue keywords first
      2. Batch cap: max _KEYWORD_BATCH_CAP per cycle
      3. Shared throttle: waits for cooldown + manual search mutual exclusion
    """
    from app.services.search_throttle import throttle

    logger.info("Running keyword search check cycle")
    _task_start("keyword_search", "keyword_search", "检查关键词搜索任务")
    try:
        # Read-only: fetch due keyword IDs
        due_batch: list[tuple[float, int, str]] = []
        async with AsyncSessionLocal() as db:
            try:
                from app.models.search_keyword import SearchKeyword
                result = await db.execute(
                    select(SearchKeyword).where(SearchKeyword.is_active == True)
                )
                keywords = list(result.scalars().all())

                now = datetime.utcnow()
                due_keywords = []
                for kw in keywords:
                    interval_min = getattr(kw, "schedule_minutes", None) or (getattr(kw, "schedule_hours", 12) or 12) * 60
                    if kw.last_searched_at:
                        minutes_since = (now - kw.last_searched_at).total_seconds() / 60
                        if minutes_since < interval_min:
                            continue
                        overdue_ratio = minutes_since / max(interval_min, 1)
                    else:
                        overdue_ratio = 999.0
                    due_keywords.append((overdue_ratio, kw.id, kw.keyword))

                due_keywords.sort(key=lambda x: x[0], reverse=True)
                due_batch = due_keywords[:_KEYWORD_BATCH_CAP]
            except Exception as e:
                logger.error(f"Keyword search job error: {e}")

        if not due_batch:
            logger.info("[KeywordSearch] No keywords due this cycle")
            return

        logger.info(
            f"[KeywordSearch] {len(due_batch)} keywords due, "
            f"processing top {len(due_batch)} this cycle"
        )

        for idx, (ratio, kw_id, kw_text) in enumerate(due_batch, 1):
            acquired = await throttle.acquire(manual=False, timeout=_KEYWORD_ACQUIRE_TIMEOUT)
            if not acquired:
                logger.warning(
                    f"[KeywordSearch] Could not acquire throttle for '{kw_text}' "
                    f"(timeout={_KEYWORD_ACQUIRE_TIMEOUT}s), skipping rest of batch"
                )
                break

            throttle.mark_start(acquired, kw_text)
            _task_update("keyword_search", f"搜索 {kw_text} ({idx}/{len(due_batch)})")
            logger.info(
                f"[KeywordSearch] [{idx}/{len(due_batch)}] Searching '{kw_text}' "
                f"(overdue ratio={ratio:.1f})"
            )
            _released = False
            async with AsyncSessionLocal() as db:
                try:
                    from app.models.search_keyword import SearchKeyword
                    kw = await db.get(SearchKeyword, kw_id)
                    if kw:
                        _released = await _execute_keyword_search(db, kw, throttle, acquired)
                    else:
                        throttle.release(acquired, success=False)
                        _released = True
                except Exception as e:
                    logger.error(f"Keyword search error for '{kw_text}': {e}")
                finally:
                    if not _released:
                        throttle.release(acquired, success=False)
    finally:
        _task_end("keyword_search")


async def _execute_keyword_search(db, kw, throttle_ref=None, instance_idx=None) -> bool:
    """Execute a search for a single keyword and persist + analyze results.

    Returns True if throttle was already released by this function, False otherwise.
    The throttle is released early after Playwright data collection to allow other
    searches to proceed while DB analysis runs concurrently.
    """
    _throttle_freed = False

    def _release_throttle(success: bool):
        nonlocal _throttle_freed
        if throttle_ref and not _throttle_freed:
            throttle_ref.release(instance_idx, success=success)
            _throttle_freed = True

    try:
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

        source_label = f"pool#{pool_cookie_id}" if pool_cookie_id else "global"
        logger.info(f"[KeywordSearch] Using Playwright browser search for '{kw.keyword}' (cookie: {source_label})")
        async for page_data in playwright_search_stream(
            keyword=kw.keyword,
            cookie_str=cookie_str,
            max_pages=10,
            sort_type=0,
        ):
            if page_data.get("done"):
                break
            if page_data.get("error"):
                logger.warning(
                    f"[KeywordSearch] Playwright error for '{kw.keyword}': "
                    f"{page_data.get('message', 'unknown')}"
                )
                continue
            all_items.extend(page_data.get("items", []))

        # Release Playwright slot early — analysis below only uses DB + LLM
        _release_throttle(success=bool(all_items))

        if not all_items:
            logger.info(f"Keyword '{kw.keyword}' returned 0 results")
            if cookie_str:
                await report_cookie_failure(db, cookie_str, task="search")
                await db.commit()
            kw.last_searched_at = datetime.utcnow()
            kw.last_search_success = False
            kw.last_search_video_count = 0
            kw.last_search_author_count = 0
            await db.commit()
            return _throttle_freed

        if cookie_str:
            await report_cookie_success(db, cookie_str, task="search")
            await db.commit()

        # Persist
        snapshot = await persist_search_results(
            db,
            keyword_text=kw.keyword,
            search_type=kw.search_type,
            all_items=all_items,
            keyword_id=kw.id,
        )
        await db.commit()

        # Analyze (benchmark + demand-match scoring for discovered authors)
        try:
            await analyze_snapshot(db, snapshot.id)
            await db.commit()
        except Exception as ae:
            logger.error(f"Analysis error for keyword '{kw.keyword}': {ae}")

        logger.info(f"Keyword search completed: '{kw.keyword}', {len(all_items)} results")
        return _throttle_freed

    except Exception as e:
        logger.error(f"Error in keyword search '{kw.keyword}': {e}")
        _release_throttle(success=False)
        try:
            await db.rollback()
        except Exception:
            pass
        return _throttle_freed


async def _learning_job():
    """Self-learning job — analyze feedback signals and adjust scoring weights."""
    logger.info("Running self-learning cycle")

    async with AsyncSessionLocal() as db:
        try:
            from app.services.feedback_learning_service import apply_learning

            result = await apply_learning(db)
            if result.get("applied"):
                await db.commit()
                logger.info(
                    f"[Learning] Applied weight adjustments: {result.get('new_drift', {})} "
                    f"(sample_size={result.get('sample_size', 0)}, "
                    f"approval_rate={result.get('approval_rate', 'N/A')})"
                )

                # Notify user about learning update
                drift_report = result.get("drift_report", {})
                if drift_report.get("total_drift", 0) > 0.05:
                    await emit_notification(
                        db,
                        type="learning_update",
                        title="自学习权重更新",
                        message=f"系统根据您的审核习惯微调了评分权重 (漂移量: {drift_report['total_drift']:.1%})",
                        level="info",
                        link_url="/settings",
                    )
                    await db.commit()
            else:
                logger.info(f"[Learning] No adjustments: {result.get('message', 'N/A')}")

        except Exception as e:
            logger.error(f"Learning job error: {e}")


async def _author_demand_match_job():
    """Periodically re-evaluate discovered authors using the new quality system.

    Finds authors not yet evaluated (or stale) and runs batch_evaluate_works.
    """
    logger.info("Running author quality evaluation cycle")

    async with AsyncSessionLocal() as db:
        try:
            from app.services.demand_profile_service import get_active_profile
            from app.services.work_quality_service import batch_evaluate_works
            from app.services.demand_scoring_service import create_recommendations_from_quality
            from app.models.discovered_author import DiscoveredAuthor as DA
            from app.models.video import Video as _Video
            from app.models.author import Author
            from datetime import timedelta

            profile = await get_active_profile(db)
            if not profile:
                logger.debug("[AuthorQualityEval] No active demand profile, skipping")
                return

            cutoff = datetime.utcnow() - timedelta(days=7)

            # Only re-evaluate auto-selected (funnel-picked) authors
            candidates_q = await db.execute(
                select(DA).where(
                    DA.auto_selected == True,  # noqa: E712
                    (DA.quality_evaluated_at == None) |  # noqa: E711
                    (DA.quality_evaluated_at < cutoff),
                ).order_by(DA.updated_at.desc())
                .limit(20)
            )
            candidates = list(candidates_q.scalars().all())

            if not candidates:
                logger.debug("[AuthorQualityEval] No authors need evaluation")
                return

            eval_count = 0
            all_video_ids = []
            for da in candidates:
                author_q = await db.execute(
                    select(Author.id).where(Author.sec_uid == da.sec_uid)
                )
                author_id = author_q.scalar_one_or_none()
                if not author_id:
                    continue

                vid_q = await db.execute(
                    select(_Video).where(_Video.author_id == author_id)
                    .order_by(_Video.publish_time.desc())
                    .limit(20)
                )
                videos = list(vid_q.scalars().all())
                if not videos:
                    continue

                try:
                    result = await batch_evaluate_works(db, da, videos, profile)
                    all_video_ids.extend([r["video_id"] for r in result.get("results", [])])
                    eval_count += 1
                except Exception as ev_err:
                    logger.error(f"[AuthorQualityEval] {da.nickname}: {ev_err}")

            if all_video_ids:
                await create_recommendations_from_quality(db, profile, all_video_ids)

            await db.commit()

            if eval_count > 0:
                logger.info(f"[AuthorQualityEval] Evaluated {eval_count} authors")

                quality_authors = [da for da in candidates if (da.quality_work_ratio or 0) > 0.3]
                if quality_authors:
                    names = ", ".join(da.nickname for da in quality_authors[:3])
                    await emit_notification(
                        db,
                        type="author_match",
                        title="发现优质对标作者",
                        message=f"系统发现 {len(quality_authors)} 位优质作者: {names}",
                        level="success",
                        link_url="/resources?tab=authors",
                    )
                    await db.commit()

        except Exception as e:
            logger.error(f"Author quality evaluation job error: {e}")


async def _periodic_refilter_job():
    """Periodically re-evaluate authors with stale quality evaluations.

    Uses the new batch quality evaluation system.
    """
    logger.info("Running periodic quality re-evaluation job")

    async with AsyncSessionLocal() as db:
        try:
            from app.services.demand_profile_service import get_active_profile
            from app.services.work_quality_service import batch_evaluate_works
            from app.models.discovered_author import DiscoveredAuthor as DA
            from app.models.video import Video as _Video
            from app.models.author import Author
            from datetime import timedelta

            profile = await get_active_profile(db)
            if not profile:
                return

            stale_cutoff = datetime.utcnow() - timedelta(days=7)

            stale_q = await db.execute(
                select(DA).where(
                    DA.auto_selected == True,  # noqa: E712
                    DA.quality_evaluated_at != None,  # noqa: E711
                    DA.quality_evaluated_at < stale_cutoff,
                ).order_by(DA.avg_content_score.desc())
                .limit(15)
            )
            stale_authors = list(stale_q.scalars().all())

            if not stale_authors:
                logger.debug("[ReEval] No stale authors")
                return

            for da in stale_authors:
                author_q = await db.execute(
                    select(Author.id).where(Author.sec_uid == da.sec_uid)
                )
                author_id = author_q.scalar_one_or_none()
                if not author_id:
                    continue
                vid_q = await db.execute(
                    select(_Video).where(_Video.author_id == author_id)
                    .order_by(_Video.publish_time.desc()).limit(20)
                )
                videos = list(vid_q.scalars().all())
                if videos:
                    try:
                        await batch_evaluate_works(db, da, videos, profile, force=True)
                    except Exception as ev_err:
                        logger.error(f"[ReEval] {da.nickname}: {ev_err}")

            await db.commit()
            logger.info(f"[ReEval] Re-evaluated {len(stale_authors)} authors")

        except Exception as e:
            logger.error(f"Periodic re-evaluation job error: {e}")


async def _smart_reeval_job():
    """Smart re-evaluation — update activity status and re-evaluate due authors."""
    logger.info("Running smart re-evaluation job")

    async with AsyncSessionLocal() as db:
        try:
            from app.services.trend_analysis_service import determine_reeval_interval
            from app.services.activity_analysis_service import batch_analyze_activity
            from app.services.demand_profile_service import get_active_profile
            from app.services.work_quality_service import batch_evaluate_works
            from app.models.discovered_author import DiscoveredAuthor as DA
            from app.models.video import Video as _Video
            from app.models.author import Author
            from datetime import timedelta

            profile = await get_active_profile(db)
            if not profile:
                return

            # Only re-evaluate auto-selected (funnel-picked) authors
            eval_q = await db.execute(
                select(DA).where(
                    DA.auto_selected == True,  # noqa: E712
                    DA.quality_evaluated_at != None,  # noqa: E711
                )
            )
            evaluated_authors = list(eval_q.scalars().all())

            if not evaluated_authors:
                logger.debug("[SmartReeval] No evaluated authors to check")
                return

            due_authors = []
            for author in evaluated_authors:
                interval_hours = determine_reeval_interval(
                    getattr(author, "activity_status", "") or "",
                    "relevant",
                )
                if interval_hours <= 0:
                    due_authors.append(author)
                    continue
                cutoff = datetime.utcnow() - timedelta(hours=interval_hours)
                last_eval = author.quality_evaluated_at or author.updated_at
                if last_eval is None or last_eval < cutoff:
                    due_authors.append(author)

            if not due_authors:
                logger.debug("[SmartReeval] No authors due for re-evaluation")
                return

            due_authors = due_authors[:20]

            # Step 1: Update activity status
            try:
                act_results = await batch_analyze_activity(db, due_authors)
                await db.commit()
                logger.info(f"[SmartReeval] Updated activity for {len(act_results)} authors")
            except Exception as ae:
                logger.error(f"[SmartReeval] Activity analysis error: {ae}")

            # Step 2: Re-evaluate using new quality system
            for da in due_authors:
                author_q = await db.execute(
                    select(Author.id).where(Author.sec_uid == da.sec_uid)
                )
                author_id = author_q.scalar_one_or_none()
                if not author_id:
                    continue
                vid_q = await db.execute(
                    select(_Video).where(_Video.author_id == author_id)
                    .order_by(_Video.publish_time.desc()).limit(20)
                )
                videos = list(vid_q.scalars().all())
                if videos:
                    try:
                        await batch_evaluate_works(db, da, videos, profile, force=True)
                    except Exception as ev_err:
                        logger.error(f"[SmartReeval] {da.nickname}: {ev_err}")

            await db.commit()
            logger.info(f"[SmartReeval] Re-evaluated {len(due_authors)} authors")

        except Exception as e:
            logger.error(f"Smart re-evaluation job error: {e}")


async def _backfill_incomplete_authors_job():
    """Periodically retry fetching profile data for authors with missing info.

    Targets authors with empty avatar_url or nickname='Unknown' or follower_count=0.
    Runs at most 10 authors per cycle to avoid rate-limiting.
    """
    import asyncio as _aio
    from app.core.crawler import fetch_author_info
    from app.models.discovered_author import DiscoveredAuthor
    from sqlalchemy import or_

    try:
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(Author).where(
                    or_(
                        Author.avatar_url == "",
                        Author.avatar_url.is_(None),
                        Author.nickname == "Unknown",
                        Author.nickname == "",
                        Author.follower_count == 0,
                    )
                ).limit(10)
            )
            incomplete = list(result.scalars().all())
            if not incomplete:
                return

            logger.info(f"[BackfillAuthors] Found {len(incomplete)} authors with incomplete profiles")

            for author in incomplete:
                try:
                    info = await fetch_author_info(author.sec_uid)
                    if info and info.get("nickname"):
                        await upsert_author_ssot(
                            db,
                            sec_uid=author.sec_uid,
                            nickname=info["nickname"],
                            avatar_url=info.get("avatar_url", author.avatar_url) or "",
                            signature=info.get("signature", author.signature) or "",
                            unique_id=info.get("unique_id", author.unique_id) or "",
                            follower_count=info.get("follower_count", 0) or 0,
                            following_count=info.get("following_count", 0) or 0,
                            aweme_count=info.get("aweme_count", 0) or 0,
                            total_favorited=info.get("total_favorited", 0) or 0,
                        )
                        logger.info(f"[BackfillAuthors] Updated {author.nickname} ({author.sec_uid})")
                    else:
                        disc_result = await db.execute(
                            select(DiscoveredAuthor).where(DiscoveredAuthor.sec_uid == author.sec_uid)
                        )
                        disc = disc_result.scalar_one_or_none()
                        if disc and disc.nickname and disc.nickname != author.nickname:
                            await upsert_author_ssot(
                                db,
                                sec_uid=author.sec_uid,
                                nickname=disc.nickname or "",
                                avatar_url=disc.avatar_url or "",
                                follower_count=disc.follower_count or 0,
                            )
                            logger.info(f"[BackfillAuthors] Used DiscoveredAuthor fallback for {author.sec_uid}")
                except Exception as e:
                    logger.warning(f"[BackfillAuthors] Failed for {author.sec_uid}: {e}")

                await _aio.sleep(2)

            await db.commit()
            logger.info(f"[BackfillAuthors] Cycle done, processed {len(incomplete)} authors")
    except Exception as e:
        logger.error(f"[BackfillAuthors] Job error: {e}")
