"""Monitor helpers: shared post-processing logic for sync runners.

Extracted from scheduler_service.py to be reused by pipeline task runners.
"""

import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.author import Author
from app.models.video import Video
from app.services.entity_ssot_service import upsert_author_ssot, upsert_video_ssot
from app.services.video_service import record_metrics_snapshot
from app.services.viral_service import update_viral_scores_for_author
from app.services.notification_service import emit_notification

logger = logging.getLogger(__name__)


async def inject_new_work_recommendations(db: AsyncSession, new_videos: list, author: Author):
    """Create immediate 'new_work' recommendations for every new video from monitored authors."""
    from app.models.recommendation import Recommendation
    from app.services.demand_profile_service import get_active_profile

    try:
        profile = await get_active_profile(db)
        if not profile:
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


async def inject_demand_scoring(db: AsyncSession, video_ids: list[int], source: str = "monitor"):
    """Create recommendations for quality-evaluated videos."""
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
                f"skipped {result['skipped']}"
            )
    except Exception as e:
        logger.error(f"[DemandScoring/{source}] Error: {e}")


async def post_process_video_list(
    db: AsyncSession,
    author: Author,
    videos_data: list[dict],
):
    """Full post-processing after fetching an author's video list.

    Handles: new video detection, metrics snapshots, viral scoring,
    notifications, new_work recommendations, demand scoring.

    Returns the number of new videos found.
    """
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

    # New work recommendations
    if new_videos:
        await inject_new_work_recommendations(db, new_videos, author)

    # Update newest_video_at
    newest_q = await db.execute(
        select(Video.publish_time)
        .where(Video.author_id == author.id, Video.publish_time != None)
        .order_by(Video.publish_time.desc())
        .limit(1)
    )
    newest_pt = newest_q.scalar_one_or_none()
    if newest_pt:
        await upsert_author_ssot(db, sec_uid=author.sec_uid, newest_video_at=newest_pt)

    # Viral scoring
    await update_viral_scores_for_author(db, author.id)
    await db.commit()

    # Viral notifications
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

    await db.commit()

    # LLM demand scoring for new videos
    if new_videos:
        all_video_ids = list({v.id for v in all_videos if v.id} | {v.id for v in new_videos if v.id})
        await inject_demand_scoring(db, all_video_ids, source=f"author/{author.nickname}")

    # Update last_check_at
    await upsert_author_ssot(
        db,
        sec_uid=author.sec_uid,
        consecutive_fail_count=0,
        last_check_at=datetime.utcnow(),
    )
    await db.commit()

    return len(new_videos)


async def post_process_video_detail(db: AsyncSession, video: Video, detail: dict):
    """Full post-processing after fetching a video's detail/metrics.

    Handles: SSOT update, metrics snapshot, viral score recalculation.
    """
    import json
    from app.services.viral_service import calculate_viral_score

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

    await record_metrics_snapshot(db, video)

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
    return video
