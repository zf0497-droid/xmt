"""Analytics and dashboard API routes."""

import json
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.author import Author
from app.models.video import Video
from app.models.metrics import MetricsHistory
from app.models.topic_selection import TopicSelection
from app.services.viral_service import update_all_viral_scores
from app.services.scheduler_service import get_scheduler_status

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/overview")
async def dashboard_overview(db: AsyncSession = Depends(get_db)):
    """Dashboard overview stats."""
    # Author counts
    total_authors = (await db.execute(select(func.count(Author.id)))).scalar() or 0
    monitoring_authors = (await db.execute(
        select(func.count(Author.id)).where(Author.is_monitoring == True)
    )).scalar() or 0

    # Video counts
    total_videos = (await db.execute(select(func.count(Video.id)))).scalar() or 0

    # Today's viral videos (Beijing timezone UTC+8)
    _utc_now = datetime.utcnow()
    _beijing_now = _utc_now + timedelta(hours=8)
    today_start = _beijing_now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=8)
    today_viral = (await db.execute(
        select(func.count(Video.id)).where(
            Video.viral_level.in_(["hot", "viral", "super_viral"]),
            Video.score_updated_at >= today_start,
        )
    )).scalar() or 0

    # Average viral score
    avg_score = (await db.execute(
        select(func.avg(Video.viral_score)).where(Video.viral_score > 0)
    )).scalar() or 0

    # Viral level distribution
    level_dist = {}
    for level in ["normal", "rising", "hot", "viral", "super_viral"]:
        count = (await db.execute(
            select(func.count(Video.id)).where(Video.viral_level == level)
        )).scalar() or 0
        level_dist[level] = count

    # Recent videos (last 24h)
    yesterday = datetime.utcnow() - timedelta(hours=24)
    recent_count = (await db.execute(
        select(func.count(Video.id)).where(Video.created_at >= yesterday)
    )).scalar() or 0

    # Monitor status
    monitor_status = get_scheduler_status()

    return {
        "total_authors": total_authors,
        "monitoring_authors": monitoring_authors,
        "total_videos": total_videos,
        "today_viral": today_viral,
        "avg_viral_score": round(avg_score, 1),
        "recent_videos_24h": recent_count,
        "viral_distribution": level_dist,
        "monitor_status": monitor_status,
    }


@router.get("/viral-ranking")
async def viral_ranking(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    min_level: str = "rising",
    db: AsyncSession = Depends(get_db),
):
    """Get viral video ranking sorted by score."""
    level_order = {"normal": 0, "rising": 1, "hot": 2, "viral": 3, "super_viral": 4}
    min_rank = level_order.get(min_level, 1)
    valid_levels = [k for k, v in level_order.items() if v >= min_rank]

    count_query = select(func.count(Video.id)).where(Video.viral_level.in_(valid_levels))
    total = (await db.execute(count_query)).scalar() or 0

    query = (
        select(Video, Author.nickname, Author.avatar_url, TopicSelection.status, TopicSelection.operator_name)
        .join(Author, Video.author_id == Author.id, isouter=True)
        .join(TopicSelection, Video.id == TopicSelection.video_id, isouter=True)
        .where(Video.viral_level.in_(valid_levels))
        .order_by(Video.viral_score.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(query)
    rows = result.all()

    items = []
    for row in rows:
        video = row[0]
        topic_status_val = row[3]
        topic_operator = row[4]
        items.append({
            "id": video.id,
            "aweme_id": video.aweme_id,
            "desc": video.desc,
            "cover_url": video.cover_url,
            "viral_score": video.viral_score,
            "viral_level": video.viral_level,
            "digg_count": video.digg_count,
            "comment_count": video.comment_count,
            "share_count": video.share_count,
            "play_count": video.play_count,
            "publish_time": video.publish_time.isoformat() if video.publish_time else None,
            "created_at": video.created_at.isoformat() if video.created_at else None,
            "author_nickname": row[1] or "",
            "author_avatar": row[2] or "",
            "topic_status": {
                "status": topic_status_val,
                "operator_name": topic_operator or "",
            } if topic_status_val else None,
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/trends")
async def viral_trends(
    days: int = Query(7, ge=1, le=30),
    db: AsyncSession = Depends(get_db),
):
    """Get daily viral video counts over the past N days."""
    trends = []
    for i in range(days - 1, -1, -1):
        day = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=i)
        next_day = day + timedelta(days=1)

        count = (await db.execute(
            select(func.count(Video.id)).where(
                Video.viral_level.in_(["hot", "viral", "super_viral"]),
                Video.created_at >= day,
                Video.created_at < next_day,
            )
        )).scalar() or 0

        total = (await db.execute(
            select(func.count(Video.id)).where(
                Video.created_at >= day,
                Video.created_at < next_day,
            )
        )).scalar() or 0

        trends.append({
            "date": day.strftime("%Y-%m-%d"),
            "viral_count": count,
            "total_count": total,
        })

    return {"trends": trends}


@router.get("/author-ranking")
async def author_ranking(
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Rank authors by viral video percentage."""
    result = await db.execute(
        select(
            Author.id,
            Author.nickname,
            Author.avatar_url,
            Author.follower_count,
            func.count(Video.id).label("total_videos"),
            func.sum(
                case(
                    (Video.viral_level.in_(["hot", "viral", "super_viral"]), 1),
                    else_=0,
                )
            ).label("viral_videos"),
            func.avg(Video.viral_score).label("avg_score"),
        )
        .join(Video, Author.id == Video.author_id, isouter=True)
        .group_by(Author.id)
        .order_by(func.avg(Video.viral_score).desc())
        .limit(limit)
    )

    items = []
    for row in result.all():
        total = row[4] or 0
        viral = row[5] or 0
        items.append({
            "id": row[0],
            "nickname": row[1] or "",
            "avatar_url": row[2] or "",
            "follower_count": row[3] or 0,
            "total_videos": total,
            "viral_videos": viral,
            "viral_rate": round(viral / total * 100, 1) if total > 0 else 0,
            "avg_score": round(row[6] or 0, 1),
        })

    return {"items": items}


@router.get("/potential-ranking")
async def potential_ranking(
    page_size: int = Query(10, ge=1, le=50),
    days: int = Query(7, ge=1, le=30),
    db: AsyncSession = Depends(get_db),
):
    """Get potential/trending video ranking by velocity score (rising content)."""
    cutoff = datetime.utcnow() - timedelta(days=days)

    # Get recent videos with score_detail (contains velocity dimension score)
    query = (
        select(Video, Author.nickname, Author.avatar_url, TopicSelection.status, TopicSelection.operator_name)
        .join(Author, Video.author_id == Author.id, isouter=True)
        .join(TopicSelection, Video.id == TopicSelection.video_id, isouter=True)
        .where(Video.publish_time >= cutoff)
        .where(Video.score_detail != "")
        .where(Video.score_detail.isnot(None))
    )
    result = await db.execute(query)
    rows = result.all()

    # Parse velocity score from score_detail JSON and sort
    scored_items = []
    for row in rows:
        video = row[0]
        try:
            detail = json.loads(video.score_detail or "{}")
            velocity_score = detail.get("velocity", {}).get("score", 0)
        except (json.JSONDecodeError, TypeError, AttributeError):
            velocity_score = 0

        if velocity_score <= 0:
            continue

        topic_status_val = row[3]
        topic_operator = row[4]

        scored_items.append({
            "id": video.id,
            "aweme_id": video.aweme_id,
            "desc": video.desc,
            "cover_url": video.cover_url,
            "viral_score": video.viral_score,
            "viral_level": video.viral_level,
            "velocity_score": velocity_score,
            "digg_count": video.digg_count,
            "comment_count": video.comment_count,
            "share_count": video.share_count,
            "play_count": video.play_count,
            "publish_time": video.publish_time.isoformat() if video.publish_time else None,
            "created_at": video.created_at.isoformat() if video.created_at else None,
            "author_nickname": row[1] or "",
            "author_avatar": row[2] or "",
            "topic_status": {
                "status": topic_status_val,
                "operator_name": topic_operator or "",
            } if topic_status_val else None,
        })

    # Sort by velocity score descending
    scored_items.sort(key=lambda x: x["velocity_score"], reverse=True)

    return {
        "items": scored_items[:page_size],
        "total": len(scored_items),
    }


@router.post("/recalculate")
async def recalculate_scores(db: AsyncSession = Depends(get_db)):
    """Manually recalculate all viral scores."""
    count = await update_all_viral_scores(db)
    return {"success": True, "updated": count}
