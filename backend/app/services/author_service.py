"""Author business logic."""

import logging
from datetime import datetime, timedelta
from typing import Optional, List, Tuple

from sqlalchemy import select, func, delete, case, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.author import Author
from app.models.video import Video
from app.models.author_group import author_groups
from app.core.crawler import (
    extract_sec_uid,
    resolve_short_url,
    fetch_author_info,
    fetch_all_author_videos,
)
from app.services.video_service import record_metrics_snapshot
from app.services.entity_ssot_service import upsert_author_ssot, upsert_video_ssot

logger = logging.getLogger(__name__)


async def add_author(
    db: AsyncSession,
    url: str,
    group_name: str = "default",
    check_interval: int = 0,
    hint_nickname: str = "",
    hint_avatar_url: str = "",
    hint_signature: str = "",
    hint_follower_count: int = 0,
    hint_unique_id: str = "",
) -> Optional[Author]:
    """Add a new author by URL or sec_uid.

    Steps:
      1. Resolve short URL if needed
      2. Extract sec_uid
      3. Check for duplicates
      4. Fetch author info from Douyin
      5. Fallback: use DiscoveredAuthor or hint_* params
      6. Save to database
      7. Fetch initial videos

    check_interval: 0 means use global default from settings.
    hint_*: pre-populated fields from search results to use if API fetch fails.
    """
    # If no explicit interval, use global default
    if check_interval <= 0:
        from app.config import settings
        check_interval = settings.default_check_interval or 60
    # Resolve short URL
    if "v.douyin.com" in url:
        full_url = await resolve_short_url(url)
        if full_url:
            url = full_url

    sec_uid = extract_sec_uid(url)
    if not sec_uid:
        logger.error(f"Could not extract sec_uid from: {url}")
        return None

    # Fetch info from Douyin
    info = await fetch_author_info(sec_uid)
    if not info:
        # Fallback 1: look up DiscoveredAuthor table (populated by search results)
        try:
            from app.models.discovered_author import DiscoveredAuthor
            disc_result = await db.execute(
                select(DiscoveredAuthor).where(DiscoveredAuthor.sec_uid == sec_uid)
            )
            disc = disc_result.scalar_one_or_none()
            if disc and disc.nickname:
                logger.info(f"Using DiscoveredAuthor data as fallback for {sec_uid}")
                info = {
                    "sec_uid": sec_uid,
                    "nickname": disc.nickname,
                    "avatar_url": disc.avatar_url or "",
                    "signature": "",
                    "unique_id": "",
                    "follower_count": disc.follower_count or 0,
                    "following_count": 0,
                    "aweme_count": 0,
                    "total_favorited": 0,
                }
        except Exception as e:
            logger.warning(f"DiscoveredAuthor fallback lookup failed: {e}")

    if not info:
        # Fallback 2: use hint_* params passed from frontend/caller
        if hint_nickname:
            logger.info(f"Using hint data as fallback for {sec_uid}")
            info = {
                "sec_uid": sec_uid,
                "nickname": hint_nickname,
                "avatar_url": hint_avatar_url,
                "signature": hint_signature,
                "unique_id": hint_unique_id,
                "follower_count": hint_follower_count,
                "following_count": 0,
                "aweme_count": 0,
                "total_favorited": 0,
            }
        else:
            info = {"sec_uid": sec_uid, "nickname": "Unknown"}

    author = await upsert_author_ssot(
        db,
        sec_uid=sec_uid,
        nickname=info.get("nickname", ""),
        avatar_url=info.get("avatar_url", ""),
        signature=info.get("signature", ""),
        unique_id=info.get("unique_id", ""),
        follower_count=info.get("follower_count", 0),
        following_count=info.get("following_count", 0),
        aweme_count=info.get("aweme_count", 0),
        total_favorited=info.get("total_favorited", 0),
        group_name=group_name,
        check_interval_minutes=check_interval,
        is_monitoring=True,
        force_create=True,  # User explicitly adding author
    )
    # 立即提交作者主记录，释放数据库锁，后续视频抓取在下一事务做
    await db.commit()
    logger.info(f"Author upserted: {author.nickname} ({sec_uid}), id={author.id}")

    # 在独立事务中抓取初始视频（网络 I/O 可能耗时 5-30 秒）
    try:
        videos_data = await fetch_all_author_videos(sec_uid, max_pages=3)
        for vd in videos_data:
            await upsert_video_ssot(
                db,
                aweme_id=vd.get("aweme_id", ""),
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
        await upsert_author_ssot(
            db,
            sec_uid=author.sec_uid,
            last_check_at=datetime.utcnow(),
        )
        await db.commit()
        logger.info(f"Fetched {len(videos_data)} initial videos for {author.nickname}")
    except Exception as e:
        logger.error(f"Failed to fetch initial videos for {author.nickname}: {e}")
        await db.rollback()

    return author


async def get_authors(
    db: AsyncSession,
    page: int = 1,
    page_size: int = 20,
    group: Optional[str] = None,
    search: Optional[str] = None,
    monitoring_only: bool = False,
    monitoring: Optional[bool] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    follower_min: Optional[int] = None,
    follower_max: Optional[int] = None,
    location: Optional[str] = None,
    created_days: Optional[int] = None,
) -> Tuple[List[Author], int]:
    """Get paginated list of authors."""
    query = select(Author)
    count_query = select(func.count(Author.id))

    # 起号时间子查询（最早视频发布时间）
    first_publish_subq = (
        select(func.min(Video.publish_time))
        .where(Video.author_id == Author.id, Video.publish_time.isnot(None))
        .correlate(Author)
        .scalar_subquery()
    )

    # 构建筛选条件
    conditions = []
    if group and group != "all":
        # 分组走 author_groups 关联表
        conditions.append(
            Author.id.in_(
                select(author_groups.c.author_id).where(author_groups.c.group_name == group)
            )
        )
    if search:
        conditions.append(or_(
            Author.nickname.ilike(f"%{search}%"),
            Author.unique_id.ilike(f"%{search}%"),
        ))
    if monitoring is not None:
        conditions.append(Author.is_monitoring == monitoring)
    elif monitoring_only:
        conditions.append(Author.is_monitoring == True)
    if follower_min is not None:
        conditions.append(Author.follower_count >= follower_min)
    if follower_max is not None:
        conditions.append(Author.follower_count <= follower_max)
    if location:
        conditions.append(Author.ip_location.ilike(f"%{location}%"))
    if created_days is not None:
        # 起号时间筛选 = 最早视频发布时间在N天内
        cutoff = datetime.utcnow() - timedelta(days=created_days)
        conditions.append(first_publish_subq >= cutoff)

    for cond in conditions:
        query = query.where(cond)
        count_query = count_query.where(cond)

    total = (await db.execute(count_query)).scalar() or 0

    # Sorting - handle calculated and computed fields
    if sort_by in ("like_ratio", "like_follower_ratio"):
        sort_expr = case((Author.follower_count > 0, Author.total_favorited * 1.0 / Author.follower_count), else_=0)
    elif sort_by == "created_at":
        # 起号时间 = 最早视频发布时间
        first_pub = (
            select(func.min(Video.publish_time))
            .where(Video.author_id == Author.id, Video.publish_time.isnot(None))
            .correlate(Author)
            .scalar_subquery()
        )
        sort_expr = first_pub
    elif sort_by == "publish_freq":
        # 无法直接SQL算最近3条间隔，退化为 aweme_count 排序
        sort_expr = Author.aweme_count
    elif sort_by == "yesterday_growth":
        # 昨日增粉是运行时计算的，退化为 follower_count
        sort_expr = Author.follower_count
    elif hasattr(Author, sort_by):
        sort_expr = getattr(Author, sort_by)
    else:
        sort_expr = Author.created_at

    if sort_order == "asc":
        query = query.order_by(sort_expr.asc())
    else:
        query = query.order_by(sort_expr.desc())

    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    authors = list(result.scalars().all())

    return authors, total


async def get_author(db: AsyncSession, author_id: int) -> Optional[Author]:
    """Get a single author by ID."""
    result = await db.execute(select(Author).where(Author.id == author_id))
    return result.scalar_one_or_none()


async def update_author(db: AsyncSession, author_id: int, **kwargs) -> Optional[Author]:
    """Update author fields."""
    author = await get_author(db, author_id)
    if not author:
        return None

    ssot_keys = {
        "nickname",
        "avatar_url",
        "signature",
        "unique_id",
        "follower_count",
        "following_count",
        "aweme_count",
        "total_favorited",
        "group_name",
        "tags",
        "is_monitoring",
        "check_interval_minutes",
        "last_check_at",
        "newest_video_at",
        "consecutive_fail_count",
        "baseline_play_rate",
        "baseline_engagement_rate",
        "baseline_digg_velocity",
        "baseline_updated_at",
        "quality_score",
        "quality_detail",
        "quality_updated_at",
    }
    ssot_payload = {k: v for k, v in kwargs.items() if k in ssot_keys and v is not None}
    if ssot_payload:
        author = await upsert_author_ssot(
            db,
            sec_uid=author.sec_uid,
            **ssot_payload,
        )

    # Ignore unknown/non-SSOT fields to keep Author writes centralized.
    await db.commit()
    return author


async def delete_author(db: AsyncSession, author_id: int) -> dict:
    """Delete an author and all their videos (cascade delete).

    Also cancels all pending ARQ tasks for this author to prevent re-creation.
    """
    from sqlalchemy import select, delete as sql_delete
    from app.models.discovered_author import DiscoveredAuthor
    import logging

    logger = logging.getLogger(__name__)

    author = await get_author(db, author_id)
    if not author:
        return {"success": False, "message": "博主不存在"}

    sec_uid = author.sec_uid
    nickname = author.nickname

    # Step 1: Stop monitoring first (prevent new tasks from being queued)
    author.is_monitoring = False
    await db.commit()
    logger.info(f"[DeleteAuthor] Stopped monitoring for {nickname} ({sec_uid})")

    # Step 2: Cancel all pending tasks for this author
    try:
        from app.models.sync_task import SyncTask
        from sqlalchemy import update
        result = await db.execute(
            update(SyncTask)
            .where(SyncTask.target_id == author.id, SyncTask.status == "pending")
            .values(status="failed", error_msg="博主已删除")
        )
        await db.commit()
        if result.rowcount > 0:
            logger.info(f"[DeleteAuthor] Cancelled {result.rowcount} pending tasks for {nickname}")
    except Exception as e:
        logger.warning(f"[DeleteAuthor] Failed to cancel tasks: {e}")
        # Continue with deletion even if task cancellation fails

    # Step 3: Delete all videos first
    video_result = await db.execute(sql_delete(Video).where(Video.author_id == author_id))
    deleted_videos = video_result.rowcount

    # Step 4: Delete from discovered_authors
    await db.execute(sql_delete(DiscoveredAuthor).where(DiscoveredAuthor.sec_uid == author.sec_uid))

    # Step 5: Delete author
    await db.delete(author)
    await db.commit()

    logger.info(f"[DeleteAuthor] Successfully deleted {nickname} and {deleted_videos} videos")

    return {
        "success": True,
        "message": f"博主已删除（同时删除了 {deleted_videos} 个作品）"
    }


async def refresh_author(db: AsyncSession, author_id: int) -> Optional[Author]:
    """Refresh author info and fetch new videos."""
    author = await get_author(db, author_id)
    if not author:
        return None

    # Update author info
    info = await fetch_author_info(author.sec_uid)
    if info:
        author = await upsert_author_ssot(
            db,
            sec_uid=author.sec_uid,
            nickname=info.get("nickname", author.nickname),
            avatar_url=info.get("avatar_url", author.avatar_url),
            signature=info.get("signature", author.signature),
            unique_id=info.get("unique_id", author.unique_id),
            follower_count=info.get("follower_count", author.follower_count),
            following_count=info.get("following_count", author.following_count),
            aweme_count=info.get("aweme_count", author.aweme_count),
            total_favorited=info.get("total_favorited", author.total_favorited),
            group_name=author.group_name,
            is_monitoring=author.is_monitoring,
            check_interval_minutes=author.check_interval_minutes,
        )

    # Fetch videos
    videos_data = await fetch_all_author_videos(author.sec_uid, max_pages=3)
    new_count = 0
    for vd in videos_data:
        aweme_id = vd.get("aweme_id", "")
        if not aweme_id:
            continue
        existed = bool((await db.execute(select(Video.id).where(Video.aweme_id == aweme_id))).scalar_one_or_none())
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
            new_count += 1

    await upsert_author_ssot(
        db,
        sec_uid=author.sec_uid,
        last_check_at=datetime.utcnow(),
    )
    await db.commit()

    # Trigger comment fetch for videos with comments
    try:
        from app.core.arq_tasks import enqueue_comments_fetch
        result = await db.execute(
            select(Video).where(Video.author_id == author.id).where(Video.comment_count > 0).limit(10)
        )
        videos = result.scalars().all()
        comment_tasks = 0
        for video in videos:
            await enqueue_comments_fetch(video.aweme_id)
            comment_tasks += 1
        if comment_tasks > 0:
            logger.info(f"Enqueued {comment_tasks} comment fetch tasks for author {author.nickname}")
    except Exception as e:
        logger.warning(f"Failed to enqueue comment tasks for {author.sec_uid}: {e}")

    logger.info(f"Refreshed author {author.nickname}: {new_count} new videos")
    return author


async def get_author_groups(db: AsyncSession) -> List[str]:
    """Get all unique group names."""
    result = await db.execute(
        select(Author.group_name).distinct().order_by(Author.group_name)
    )
    return [row[0] for row in result.all()]
