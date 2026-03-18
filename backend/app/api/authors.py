"""Author management API routes."""

import json
import re
from collections import Counter
from typing import Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.database import get_db
from app.schemas.author import AuthorCreate, AuthorUpdate, AuthorResponse
from app.services import author_service
from app.models.author import Author
from app.models.video import Video
from app.utils.helpers import calculate_pages

router = APIRouter(prefix="/api/authors", tags=["authors"])


@router.get("")
async def list_authors(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    group: Optional[str] = None,
    search: Optional[str] = None,
    monitoring_only: bool = False,
    monitoring: Optional[bool] = None,
    sort_by: str = Query("created_at", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order: asc, desc"),
    follower_min: Optional[int] = None,
    follower_max: Optional[int] = None,
    location: Optional[str] = None,
    created_days: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    """List all authors with pagination and filters."""
    # monitoring 参数优先（支持 true/false/不传三态），兼容旧 monitoring_only
    effective_monitoring = monitoring if monitoring is not None else (True if monitoring_only else None)

    authors, total = await author_service.get_authors(
        db, page=page, page_size=page_size,
        group=group, search=search, monitoring=effective_monitoring,
        sort_by=sort_by, sort_order=sort_order,
        follower_min=follower_min, follower_max=follower_max,
        location=location, created_days=created_days,
    )

    # Enrich with video counts
    items = []
    for author in authors:
        from app.services.follower_snapshot_service import get_yesterday_growth
        from app.services.author_group_service import get_author_groups

        total_videos = (await db.execute(
            select(func.count(Video.id)).where(Video.author_id == author.id)
        )).scalar() or 0

        growth = await get_yesterday_growth(db, author.id)
        groups = await get_author_groups(db, author.id)

        # 起号时间：最早视频发布时间
        first_publish = (await db.execute(
            select(func.min(Video.publish_time)).where(
                Video.author_id == author.id,
                Video.publish_time.isnot(None),
            )
        )).scalar()

        # 月更频率：基于最近3条视频的发布间隔
        publish_freq = None
        recent_times_result = await db.execute(
            select(Video.publish_time).where(
                Video.author_id == author.id,
                Video.publish_time.isnot(None),
            ).order_by(Video.publish_time.desc()).limit(3)
        )
        recent_times = [r[0] for r in recent_times_result.all()]
        if len(recent_times) >= 2:
            intervals = []
            for i in range(len(recent_times) - 1):
                delta = (recent_times[i] - recent_times[i + 1]).total_seconds()
                if delta > 0:
                    intervals.append(delta)
            if intervals:
                avg_interval_days = (sum(intervals) / len(intervals)) / 86400
                if avg_interval_days > 0:
                    publish_freq = round(30 / avg_interval_days, 1)

        item = AuthorResponse.model_validate(author)
        item.total_video_count = total_videos
        item.viral_video_count = 0
        item.yesterday_growth = growth["growth"]
        item.growth_trend = growth["trend"]
        item.groups = groups
        item.first_publish_at = first_publish
        item.publish_frequency = publish_freq
        items.append(item)

    return {
        "items": [i.model_dump() for i in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": calculate_pages(total, page_size),
    }


@router.post("")
async def create_author(
    body: AuthorCreate,
    db: AsyncSession = Depends(get_db),
):
    """Add a new author by Douyin URL or sec_uid."""
    author = await author_service.add_author(
        db,
        url=body.url,
        group_name=body.group_name,
        check_interval=body.check_interval_minutes,
    )
    if not author:
        raise HTTPException(status_code=400, detail="Failed to add author. Check the URL or Cookie.")

    return {"success": True, "data": AuthorResponse.model_validate(author).model_dump()}


@router.get("/groups")
async def list_groups(db: AsyncSession = Depends(get_db)):
    """List all unique author groups."""
    groups = await author_service.get_author_groups(db)
    return {"groups": groups}


@router.get("/{author_id}")
async def get_author(
    author_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get author details."""
    author = await author_service.get_author(db, author_id)
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")
    return AuthorResponse.model_validate(author).model_dump()


@router.put("/{author_id}")
async def update_author(
    author_id: int,
    body: AuthorUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update author settings."""
    author = await author_service.update_author(
        db, author_id, **body.model_dump(exclude_none=True)
    )
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")
    return {"success": True, "data": AuthorResponse.model_validate(author).model_dump()}


@router.delete("/clear-all")
async def clear_all_authors():
    """Delete ALL monitored authors and their videos. Full reset."""
    import asyncio as _aio
    from sqlalchemy import delete as sql_delete
    from app.database import AsyncSessionLocal
    from app.models.author import Author
    from app.models.video import Video
    from app.models.comment import Comment
    from app.models.discovered_author import DiscoveredAuthor
    from fastapi.responses import JSONResponse
    for attempt in range(5):
        try:
            async with AsyncSessionLocal() as fresh_db:
                # Delete in correct order: comments → videos → authors, discovered_authors
                d_comments = (await fresh_db.execute(sql_delete(Comment))).rowcount
                d_videos = (await fresh_db.execute(sql_delete(Video))).rowcount
                d_discovered = (await fresh_db.execute(sql_delete(DiscoveredAuthor))).rowcount
                d_authors = (await fresh_db.execute(sql_delete(Author))).rowcount
                await fresh_db.commit()
                return {
                    "success": True,
                    "ok": True,
                    "deleted_authors": d_authors,
                    "deleted_videos": d_videos,
                    "deleted_comments": d_comments,
                    "deleted_discovered": d_discovered,
                    "message": f"已清除 {d_authors} 个博主、{d_videos} 个视频、{d_comments} 条评论、{d_discovered} 个搜索结果"
                }
        except Exception as e:
            if "database is locked" in str(e) and attempt < 4:
                await _aio.sleep(2 * (attempt + 1))
            else:
                return JSONResponse(
                    status_code=500,
                    content={
                        "success": False,
                        "ok": False,
                        "message": str(e)[:100]
                    }
                )


@router.delete("/{author_id}")
async def delete_author(
    author_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete an author. Blocked if author has videos in library."""
    result = await author_service.delete_author(db, author_id)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.post("/batch-delete")
async def batch_delete_authors(
    filter: str = Query("search_discovered", description="Filter: search_discovered, all"),
    db: AsyncSession = Depends(get_db),
):
    """Batch delete authors by filter."""
    from sqlalchemy import delete as sql_delete
    from app.models.discovered_author import DiscoveredAuthor

    if filter == "search_discovered":
        discovered_result = await db.execute(sql_delete(DiscoveredAuthor).where(DiscoveredAuthor.sec_uid.in_(
            select(Author.sec_uid).where(Author.search_discovered == True)
        )))
        author_result = await db.execute(sql_delete(Author).where(Author.search_discovered == True))
    elif filter == "all":
        discovered_result = await db.execute(sql_delete(DiscoveredAuthor))
        author_result = await db.execute(sql_delete(Author))
    else:
        raise HTTPException(status_code=400, detail="Invalid filter")

    await db.commit()
    return {
        "success": True,
        "deleted_authors": author_result.rowcount,
        "deleted_discovered": discovered_result.rowcount
    }


@router.get("/{author_id}/stats")
async def get_author_stats(
    author_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get comprehensive author statistics for the detail page."""
    author = await author_service.get_author(db, author_id)
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")

    # Get all videos for this author
    result = await db.execute(
        select(Video)
        .where(Video.author_id == author_id)
        .order_by(Video.publish_time.desc())
    )
    videos = list(result.scalars().all())
    total = len(videos)

    if total == 0:
        return {
            "total_videos": 0,
            "viral_rate": 0,
            "avg_frequency": 0,
            "avg_engagement_rate": 0,
            "top10": [],
            "score_trend": [],
            "publish_time_distribution": [],
            "hashtag_stats": [],
            "quality": {"score": 0, "detail": {}},
        }

    # Viral rate
    viral_count = sum(1 for v in videos if v.viral_level in ("viral", "super_viral"))
    viral_rate = round(viral_count / total * 100, 1) if total > 0 else 0

    # Avg frequency (posts per week in last 30 days)
    now = datetime.utcnow()
    recent_30d = [v for v in videos if v.publish_time and (now - v.publish_time).days <= 30]
    avg_frequency = round(len(recent_30d) / 4.3, 1)

    # Avg engagement rate
    total_engagement = 0
    total_play = 0
    for v in videos[:30]:
        play = max(v.play_count or 0, 1)
        total_play += play
        total_engagement += (v.comment_count or 0) + (v.collect_count or 0) + (v.share_count or 0)
    avg_engagement_rate = round(total_engagement / total_play * 100, 2) if total_play > 0 else 0

    # Top 10 by viral_score
    top10_videos = sorted(videos, key=lambda v: v.viral_score or 0, reverse=True)[:10]
    top10 = [
        {
            "id": v.id,
            "aweme_id": v.aweme_id,
            "desc": (v.desc or "")[:60],
            "cover_url": v.cover_url,
            "viral_score": v.viral_score or 0,
            "viral_level": v.viral_level or "normal",
            "digg_count": v.digg_count or 0,
            "comment_count": v.comment_count or 0,
            "collect_count": v.collect_count or 0,
            "share_count": v.share_count or 0,
            "publish_time": v.publish_time.isoformat() if v.publish_time else None,
        }
        for v in top10_videos
    ]

    # Score trend (last 30 videos, ordered by publish time)
    recent = sorted(videos[:30], key=lambda v: v.publish_time or datetime.min)
    score_trend = [
        {
            "date": v.publish_time.isoformat() if v.publish_time else None,
            "score": v.viral_score or 0,
            "desc": (v.desc or "")[:30],
        }
        for v in recent
    ]

    # Publish time distribution (hour of day)
    hour_counts = Counter()
    weekday_counts = Counter()
    for v in videos:
        if v.publish_time:
            hour_counts[v.publish_time.hour] += 1
            weekday_counts[v.publish_time.weekday()] += 1
    publish_time_dist = [
        {"hour": h, "count": hour_counts.get(h, 0)}
        for h in range(24)
    ]

    # Hashtag stats
    hashtag_counter: Counter = Counter()
    for v in videos:
        if v.desc:
            for ht in re.findall(r"#(\S+)", v.desc):
                ht = ht.strip()
                if len(ht) >= 2:
                    hashtag_counter[ht] += 1
    hashtag_stats = [
        {"tag": tag, "count": count}
        for tag, count in hashtag_counter.most_common(30)
    ]

    # Quality score
    from app.services.author_scoring_service import compute_author_quality
    quality = await compute_author_quality(db, author_id)

    return {
        "total_videos": total,
        "viral_rate": viral_rate,
        "viral_count": viral_count,
        "avg_frequency": avg_frequency,
        "avg_engagement_rate": avg_engagement_rate,
        "top10": top10,
        "score_trend": score_trend,
        "publish_time_distribution": publish_time_dist,
        "hashtag_stats": hashtag_stats,
        "quality": quality,
    }


@router.post("/{author_id}/quality-score")
async def update_quality_score(
    author_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Recompute quality score for a specific author."""
    author = await author_service.get_author(db, author_id)
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")

    from app.services.author_scoring_service import update_author_quality
    result = await update_author_quality(db, author_id)
    return {"success": True, "data": result}


@router.post("/{author_id}/refresh")
async def refresh_author(
    author_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Refresh author info and fetch new videos."""
    author = await author_service.refresh_author(db, author_id)
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")
    return {"success": True, "data": AuthorResponse.model_validate(author).model_dump()}


@router.post("/backfill-profiles")
async def backfill_incomplete_profiles(
    db: AsyncSession = Depends(get_db),
):
    """Trigger immediate profile backfill for all authors with missing info.

    Uses the pipeline's stage 1 (author_info) mechanism via sync tasks.
    """
    from sqlalchemy import or_
    from app.services.task_worker_service import enqueue_task as _eq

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
    incomplete = result.scalars().all()
    for author in incomplete:
        await _eq(db, "author_info", author.id,
                  target_name=author.nickname or str(author.id),
                  priority=50, triggered_by="backfill")
    return {"success": True, "message": f"已排队 {len(incomplete)} 个博主资料补全任务"}


@router.post("/backfill-new-works")
async def backfill_new_work_recommendations(
    db: AsyncSession = Depends(get_db),
):
    """Trigger immediate backfill of new_work recommendations for today's videos."""
    from datetime import datetime, timedelta
    from app.models.video import Video
    from app.services.monitor_helpers import inject_new_work_recommendations

    yesterday = datetime.utcnow() - timedelta(hours=24)
    authors_result = await db.execute(
        select(Author).where(Author.is_monitoring == True)
    )
    count = 0
    for author in authors_result.scalars().all():
        vids = (await db.execute(
            select(Video).where(
                Video.author_id == author.id,
                Video.created_at >= yesterday,
            )
        )).scalars().all()
        if vids:
            await inject_new_work_recommendations(db, vids, author)
            count += len(vids)
    return {"success": True, "message": f"已回填 {count} 个新作品推荐"}


@router.post("/sync-to-discovered")
async def sync_all_to_discovered(db: AsyncSession = Depends(get_db)):
    """Sync all authors to discovered_authors table."""
    from app.services.author_sync_service import sync_author_to_discovered

    result = await db.execute(select(Author.sec_uid))
    sec_uids = result.scalars().all()

    synced = 0
    errors = []
    for sec_uid in sec_uids:
        try:
            await sync_author_to_discovered(db, sec_uid)
            synced += 1
        except Exception as e:
            errors.append(f"{sec_uid}: {str(e)}")

    return {
        "success": True,
        "total": len(sec_uids),
        "synced": synced,
        "errors": errors[:10] if errors else []
    }


@router.post("/compare")
async def compare_authors(
    author_ids: list[int],
    db: AsyncSession = Depends(get_db),
):
    """Compare multiple authors."""
    from app.services.follower_snapshot_service import get_yesterday_growth

    result = []
    for author_id in author_ids:
        author = await db.get(Author, author_id)
        if not author:
            continue

        growth = await get_yesterday_growth(db, author_id)

        result.append({
            "id": author.id,
            "nickname": author.nickname,
            "avatar_url": author.avatar_url,
            "follower_count": author.follower_count,
            "aweme_count": author.aweme_count,
            "total_favorited": author.total_favorited,
            "yesterday_growth": growth["growth"],
            "growth_trend": growth["trend"],
            "avg_intention_count": author.avg_intention_count,
            "intention_work_rate": author.intention_work_rate,
        })

    return {"authors": result}


@router.post("/{author_id}/create-content")
async def create_content(
    author_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Generate content using LLM based on author's data."""
    from app.services.llm_creation_service import prepare_author_data, call_llm_api
    from app.config import settings

    data = await prepare_author_data(db, author_id)
    if not data:
        raise HTTPException(status_code=404, detail="Author not found")

    llm_result = await call_llm_api(
        data,
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url
    )

    return llm_result


@router.post("/{author_id}/groups")
async def add_to_group(
    author_id: int,
    group_name: str,
    db: AsyncSession = Depends(get_db),
):
    """Add author to a group."""
    from app.services.author_group_service import add_author_to_group

    success = await add_author_to_group(db, author_id, group_name)
    return {"success": success}


@router.delete("/{author_id}/groups/{group_name}")
async def remove_from_group(
    author_id: int,
    group_name: str,
    db: AsyncSession = Depends(get_db),
):
    """Remove author from a group."""
    from app.services.author_group_service import remove_author_from_group

    success = await remove_author_from_group(db, author_id, group_name)
    return {"success": success}


@router.get("/{author_id}/groups")
async def get_author_groups_api(
    author_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get all groups an author belongs to."""
    from app.services.author_group_service import get_author_groups

    groups = await get_author_groups(db, author_id)
    return {"groups": groups}
