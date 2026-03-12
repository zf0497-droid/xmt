"""Video business logic."""

import json
import logging
from typing import Optional, List, Tuple
from datetime import datetime, timedelta

from sqlalchemy import select, func, or_, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.video import Video
from app.models.author import Author
from app.models.comment import Comment
from app.models.metrics import MetricsHistory
from app.models.topic_selection import TopicSelection
from app.services.entity_ssot_service import upsert_video_ssot

logger = logging.getLogger(__name__)

# Viral level rank mapping (higher = more viral)
VIRAL_LEVEL_RANK = {
    "normal": 0,
    "rising": 1,
    "hot": 2,
    "viral": 3,
    "super_viral": 4,
}

# For upward-inclusive filtering: selecting "hot" means hot + viral + super_viral
VIRAL_LEVEL_UPWARD = {
    "rising": ["rising", "hot", "viral", "super_viral"],
    "hot": ["hot", "viral", "super_viral"],
    "viral": ["viral", "super_viral"],
    "super_viral": ["super_viral"],
    "normal": ["normal"],
}


async def get_videos(
    db: AsyncSession,
    page: int = 1,
    page_size: int = 20,
    author_id: Optional[int] = None,
    search: Optional[str] = None,
    sort_by: str = "publish_time",
    sort_order: str = "desc",
    independent_monitor: Optional[bool] = None,
    time_filter: Optional[str] = None,
) -> Tuple[List[dict], int]:
    """Get paginated list of videos with author info and topic status."""
    query = (
        select(
            Video,
            Author.nickname,
            Author.avatar_url,
            TopicSelection.id,
            TopicSelection.status,
            TopicSelection.operator_name,
            Author.follower_count,
            Author.aweme_count,
            Author.total_favorited,
            Author.ip_location
        )
        .join(Author, Video.author_id == Author.id, isouter=True)
        .join(TopicSelection, Video.id == TopicSelection.video_id, isouter=True)
    )
    count_query = select(func.count(Video.id))

    if author_id:
        query = query.where(Video.author_id == author_id)
        count_query = count_query.where(Video.author_id == author_id)

    if search:
        query = query.where(Video.desc.ilike(f"%{search}%"))
        count_query = count_query.where(Video.desc.ilike(f"%{search}%"))
    if independent_monitor is not None:
        query = query.where(Video.independent_monitor == independent_monitor)
        count_query = count_query.where(Video.independent_monitor == independent_monitor)

    # Time filter (based on publish_time, using Beijing timezone UTC+8)
    if time_filter:
        utc_now = datetime.utcnow()
        beijing_now = utc_now + timedelta(hours=8)
        if time_filter == "today":
            beijing_midnight = beijing_now.replace(hour=0, minute=0, second=0, microsecond=0)
            start = beijing_midnight - timedelta(hours=8)  # convert back to UTC
        elif time_filter == "3d":
            start = utc_now - timedelta(days=3)
        elif time_filter == "7d":
            start = utc_now - timedelta(days=7)
        elif time_filter == "30d":
            start = utc_now - timedelta(days=30)
        else:
            start = None
        if start:
            query = query.where(Video.publish_time >= start)
            count_query = count_query.where(Video.publish_time >= start)

    total = (await db.execute(count_query)).scalar() or 0

    # Sorting - handle calculated fields
    if sort_by == "engagement":
        sort_expr = (Video.digg_count + Video.comment_count + Video.share_count + Video.collect_count)
    elif sort_by == "intent_count":
        sort_expr = Video.comment_count  # Placeholder: use comment_count as proxy
    elif sort_by == "intent_rate":
        total_engagement = (Video.digg_count + Video.comment_count + Video.share_count + Video.collect_count)
        sort_expr = case((total_engagement > 0, Video.comment_count * 100.0 / total_engagement), else_=0)
    else:
        sort_expr = getattr(Video, sort_by, Video.publish_time)

    if sort_order == "asc":
        query = query.order_by(sort_expr.asc())
    else:
        query = query.order_by(sort_expr.desc())

    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    rows = result.all()

    videos = []
    for row in rows:
        video = row[0]
        author_nickname = row[1]
        author_avatar = row[2]
        topic_id = row[3]
        topic_status_val = row[4]
        topic_operator = row[5]
        author_follower_count = row[6]
        author_aweme_count = row[7]
        author_total_favorited = row[8]
        author_ip_location = row[9]

        video_dict = {
            "id": video.id,
            "aweme_id": video.aweme_id,
            "author_id": video.author_id,
            "desc": video.desc,
            "cover_url": video.cover_url,
            "video_url": video.video_url,
            "duration": video.duration,
            "digg_count": video.digg_count,
            "comment_count": video.comment_count,
            "share_count": video.share_count,
            "collect_count": video.collect_count,
            "play_count": video.play_count,
            "transcript": video.transcript,
            "transcript_source": video.transcript_source,
            "subtitle_url": video.subtitle_url,
            "is_downloaded": video.is_downloaded,
            "download_path": video.download_path,
            "independent_monitor": video.independent_monitor,
            "last_monitored_at": video.last_monitored_at.isoformat() if video.last_monitored_at else None,
            "publish_time": video.publish_time.isoformat() if video.publish_time else None,
            "created_at": video.created_at.isoformat() if video.created_at else None,
            "updated_at": video.updated_at.isoformat() if video.updated_at else None,
            "author_nickname": author_nickname or "",
            "author_avatar": author_avatar or "",
            "author_follower_count": author_follower_count or 0,
            "author_total_favorited": author_total_favorited or 0,
            "author_location": author_ip_location or "",
            "total_video_count": author_aweme_count or 0,
            "topic_status": {
                "id": topic_id,
                "status": topic_status_val,
                "operator_name": topic_operator or "",
            } if topic_status_val else None,
        }
        videos.append(video_dict)

    return videos, total


async def get_video(db: AsyncSession, video_id: int) -> Optional[dict]:
    """Get a single video with author info and topic status."""
    result = await db.execute(
        select(Video, Author.nickname, Author.avatar_url, TopicSelection)
        .join(Author, Video.author_id == Author.id, isouter=True)
        .join(TopicSelection, Video.id == TopicSelection.video_id, isouter=True)
        .where(Video.id == video_id)
    )
    row = result.first()
    if not row:
        return None

    video = row[0]
    ts = row[3]  # TopicSelection or None

    # Parse score_detail JSON
    score_breakdown = None
    score_detail_raw = getattr(video, "score_detail", "") or ""
    if score_detail_raw:
        try:
            score_breakdown = json.loads(score_detail_raw)
        except (json.JSONDecodeError, TypeError):
            pass

    topic_status = None
    if ts:
        topic_status = {
            "id": ts.id,
            "status": ts.status,
            "operator_name": ts.operator_name or "",
            "notes": ts.notes or "",
            "tags": ts.tags or "",
            "created_at": ts.created_at.isoformat() if ts.created_at else None,
            "updated_at": ts.updated_at.isoformat() if ts.updated_at else None,
        }

    return {
        "id": video.id,
        "aweme_id": video.aweme_id,
        "author_id": video.author_id,
        "desc": video.desc,
        "cover_url": video.cover_url,
        "video_url": video.video_url,
        "duration": video.duration,
        "digg_count": video.digg_count,
        "comment_count": video.comment_count,
        "share_count": video.share_count,
        "collect_count": video.collect_count,
        "play_count": video.play_count,
        "viral_score": getattr(video, "viral_score", 0),
        "viral_level": getattr(video, "viral_level", "normal"),
        "anomaly_flag": getattr(video, "anomaly_flag", "none") or "none",
        "score_breakdown": score_breakdown,
        "transcript": video.transcript,
        "transcript_source": video.transcript_source,
        "subtitle_url": video.subtitle_url,
        "is_downloaded": video.is_downloaded,
        "download_path": video.download_path,
        "independent_monitor": getattr(video, "independent_monitor", False) or False,
        "monitor_interval_minutes": getattr(video, "monitor_interval_minutes", 0) or 0,
        "last_monitored_at": video.last_monitored_at.isoformat() if getattr(video, "last_monitored_at", None) else None,
        "comments_fetched_at": video.comments_fetched_at.isoformat() if getattr(video, "comments_fetched_at", None) else None,
        # Phase 1.1: Content classification
        "content_category": getattr(video, "content_category", "") or "",
        "has_cta": getattr(video, "has_cta", False) or False,
        "cta_type": getattr(video, "cta_type", "") or "",
        "estimated_roi_tier": getattr(video, "estimated_roi_tier", "") or "",
        "is_paid_traffic": getattr(video, "is_paid_traffic", False) or False,
        # Quality evaluation
        "content_type_label": getattr(video, "content_type_label", "") or "",
        "content_score": getattr(video, "content_score", 0) or 0,
        "effect_metric": getattr(video, "effect_metric", 0) or 0,
        "effect_metric_name": getattr(video, "effect_metric_name", "") or "",
        "is_quality_work": getattr(video, "is_quality_work", False) or False,
        "quality_reason": getattr(video, "quality_reason", "") or "",
        "evaluation_status": getattr(video, "evaluation_status", "") or "",
        "quality_evaluated_at": video.quality_evaluated_at.isoformat() if getattr(video, "quality_evaluated_at", None) else None,
        "publish_time": video.publish_time.isoformat() if video.publish_time else None,
        "created_at": video.created_at.isoformat() if video.created_at else None,
        "updated_at": video.updated_at.isoformat() if video.updated_at else None,
        "author_nickname": row[1] or "",
        "author_avatar": row[2] or "",
        "topic_status": topic_status,
    }


async def get_video_metrics_history(
    db: AsyncSession,
    video_id: int,
    limit: int = 100,
) -> List[MetricsHistory]:
    """Get metrics history for a video."""
    result = await db.execute(
        select(MetricsHistory)
        .where(MetricsHistory.video_id == video_id)
        .order_by(MetricsHistory.recorded_at.asc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def record_metrics_snapshot(db: AsyncSession, video: Video) -> None:
    """Record a metrics snapshot for trend tracking.

    Cumulative metrics (digg/comment/share/collect/play) are monotonic-enforced:
    if the API returns a value lower than the last snapshot, the previous value
    is kept to avoid spurious dips caused by inconsistent API responses.
    """
    last_result = await db.execute(
        select(MetricsHistory)
        .where(MetricsHistory.video_id == video.id)
        .order_by(MetricsHistory.recorded_at.desc())
        .limit(1)
    )
    last = last_result.scalar_one_or_none()

    digg = video.digg_count or 0
    comment = video.comment_count or 0
    share = video.share_count or 0
    collect = video.collect_count or 0
    play = video.play_count or 0

    if last:
        digg = max(digg, last.digg_count or 0)
        comment = max(comment, last.comment_count or 0)
        share = max(share, last.share_count or 0)
        collect = max(collect, last.collect_count or 0)
        play = max(play, last.play_count or 0)

    snapshot = MetricsHistory(
        video_id=video.id,
        digg_count=digg,
        comment_count=comment,
        share_count=share,
        collect_count=collect,
        play_count=play,
        viral_score=video.viral_score,
        recorded_at=datetime.utcnow(),
    )
    db.add(snapshot)


def _is_url_likely_expired(url: str) -> bool:
    """Check if a Douyin CDN video URL is likely expired based on its embedded timestamp."""
    import re, time
    if not url:
        return True
    # Douyin CDN URLs embed a hex timestamp in the path, e.g. /69992b5f/
    m = re.search(r"/([0-9a-f]{8})/", url)
    if m:
        try:
            expiry_ts = int(m.group(1), 16)
            if expiry_ts < time.time():
                return True
        except ValueError:
            pass
    return False


async def ensure_fresh_video_url(db: AsyncSession, video: Video, force: bool = False) -> str:
    """Ensure the video has a valid (non-expired) video_url.

    Strategy 1: fetch_video_detail (API + SSR) — fast but unreliable
    Strategy 2: If video has an author, fetch author's post list and find matching video — reliable
    Strategy 3: Return existing URL if available (may be expired but worth trying)

    force=True: always attempt Strategy 2 even if URL exists (used by /refresh endpoint)
    """
    from app.core.crawler import fetch_video_detail

    got_fresh_url = False
    detail = await fetch_video_detail(video.aweme_id)
    if detail:
        fresh_url = detail.get("video_url", "")
        fresh_cover = detail.get("cover_url", "")
        fresh_subtitle = detail.get("subtitle_url", "")
        if fresh_url:
            got_fresh_url = True

        detail_updated = bool(
            fresh_url
            or fresh_cover
            or fresh_subtitle
            or any((detail.get(field) or 0) > 0 for field in ("digg_count", "comment_count", "share_count", "collect_count", "play_count"))
        )
        if detail_updated:
            video = await upsert_video_ssot(
                db,
                aweme_id=video.aweme_id,
                author_id=video.author_id,
                cover_url=fresh_cover,
                video_url=fresh_url,
                subtitle_url=fresh_subtitle,
                digg_count=detail.get("digg_count", 0) or 0,
                comment_count=detail.get("comment_count", 0) or 0,
                share_count=detail.get("share_count", 0) or 0,
                collect_count=detail.get("collect_count", 0) or 0,
                play_count=detail.get("play_count", 0) or 0,
            )
            await db.commit()
            logger.info(f"Refreshed URLs for video {video.aweme_id}")

        if got_fresh_url and not force:
            return video.video_url

    # Strategy 2: Deep-paginate through author's post list to find the exact video.
    # Runs when: (a) no fresh URL from Strategy 1, OR (b) force=True, OR (c) URL is expired
    need_strategy2 = not got_fresh_url or force or _is_url_likely_expired(video.video_url)
    if need_strategy2 and video.author_id:
        try:
            from app.core.crawler import _fetch_videos_from_api
            from app.models.author import Author
            import asyncio as _asyncio

            author_result = await db.execute(
                select(Author).where(Author.id == video.author_id)
            )
            author = author_result.scalar_one_or_none()
            if author and author.sec_uid:
                target_id = str(video.aweme_id)
                logger.info(f"Deep-searching author {author.nickname} posts for video {target_id}")
                cursor = 0
                max_pages = 30  # up to ~600 videos
                for page in range(max_pages):
                    batch = await _fetch_videos_from_api(author.sec_uid, max_cursor=cursor)
                    for work in batch["videos"]:
                        if str(work.get("aweme_id")) == target_id:
                            work_url = work.get("video_url", "")
                            if work_url:
                                video = await upsert_video_ssot(
                                    db,
                                    aweme_id=video.aweme_id,
                                    author_id=video.author_id,
                                    cover_url=work.get("cover_url", "") or "",
                                    video_url=work_url,
                                    subtitle_url=work.get("subtitle_url", "") or "",
                                    digg_count=work.get("digg_count", 0) or 0,
                                    comment_count=work.get("comment_count", 0) or 0,
                                    share_count=work.get("share_count", 0) or 0,
                                    collect_count=work.get("collect_count", 0) or 0,
                                    play_count=work.get("play_count", 0) or 0,
                                )
                                await db.commit()
                                logger.info(f"Found video URL on page {page+1} for {target_id}")
                                return video.video_url
                    if not batch["has_more"]:
                        logger.info(f"Author has no more videos after page {page+1}, target not found")
                        break
                    cursor = batch["max_cursor"]
                    await _asyncio.sleep(0.5)
                else:
                    logger.warning(f"Exhausted {max_pages} pages without finding {target_id}")
        except Exception as e:
            logger.warning(f"Author post list fallback failed for {video.aweme_id}: {e}")

    return video.video_url or ""
