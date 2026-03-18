"""Entity SSOT service.

Single Source of Truth (SSOT) merge/upsert helpers for Author and Video.
All multi-source writes should converge to these helpers.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.author import Author
from app.models.video import Video
from app.models.discovered_author import DiscoveredAuthor
from app.services.field_mapping import (
    AUTHOR_TO_DISCOVERED_BASIC_FIELDS,
    AUTHOR_TO_DISCOVERED_STATS_FIELDS,
)
from app.services.author_sync_service import sync_author_to_discovered


_TRANSCRIPT_SOURCE_RANK = {
    "none": 0,
    "desc": 1,
    "whisper": 2,
    "asr": 2,
    "subtitle": 3,
}


def _pick_non_empty(current: str, incoming: str) -> str:
    cur = (current or "").strip()
    inc = (incoming or "").strip()
    if inc and not cur:
        return inc
    if inc and cur and len(inc) > len(cur):
        return inc
    return current or ""


def _pick_max(current: Optional[int], incoming: Optional[int]) -> int:
    return max(int(current or 0), int(incoming or 0))


async def upsert_author_ssot(
    db: AsyncSession,
    *,
    sec_uid: str,
    nickname: str = "",
    avatar_url: str = "",
    signature: str = "",
    unique_id: str = "",
    follower_count: int = 0,
    following_count: int = 0,
    aweme_count: int = 0,
    total_favorited: int = 0,
    ip_location: str = "",
    enterprise_verify_reason: str = "",
    group_name: str = "",
    tags: Optional[str] = None,
    is_monitoring: Optional[bool] = None,
    check_interval_minutes: Optional[int] = None,
    last_check_at: Optional[datetime] = None,
    newest_video_at: Optional[datetime] = None,
    consecutive_fail_count: Optional[int] = None,
    baseline_play_rate: Optional[float] = None,
    baseline_engagement_rate: Optional[float] = None,
    baseline_digg_velocity: Optional[float] = None,
    baseline_updated_at: Optional[datetime] = None,
    quality_score: Optional[float] = None,
    quality_detail: Optional[str] = None,
    quality_updated_at: Optional[datetime] = None,
    force_create: bool = False,
) -> Author:
    result = await db.execute(select(Author).where(Author.sec_uid == sec_uid))
    author = result.scalar_one_or_none()

    if not author:
        # Safety check: Don't re-create if explicitly adding (force_create=True)
        # This prevents monitoring tasks from resurrecting deleted authors
        if not force_create and is_monitoring is None:
            import logging
            logging.getLogger(__name__).warning(
                f"[SSOT] Skipping author creation for {sec_uid} - author doesn't exist and force_create=False"
            )
            return None
        author = Author(
            sec_uid=sec_uid,
            nickname=(nickname or "").strip() or "未知博主",
            avatar_url=avatar_url or "",
            signature=signature or "",
            unique_id=unique_id or "",
            follower_count=max(0, int(follower_count or 0)),
            following_count=max(0, int(following_count or 0)),
            aweme_count=max(0, int(aweme_count or 0)),
            total_favorited=max(0, int(total_favorited or 0)),
            ip_location=ip_location or "",
            enterprise_verify_reason=enterprise_verify_reason or "",
            group_name=group_name or "default",
            tags=tags or "",
            is_monitoring=bool(is_monitoring) if is_monitoring is not None else False,
            check_interval_minutes=max(1, int(check_interval_minutes or 60)),
            last_check_at=last_check_at,
            newest_video_at=newest_video_at,
            consecutive_fail_count=max(0, int(consecutive_fail_count or 0)),
            baseline_play_rate=float(baseline_play_rate) if baseline_play_rate is not None else None,
            baseline_engagement_rate=float(baseline_engagement_rate) if baseline_engagement_rate is not None else None,
            baseline_digg_velocity=float(baseline_digg_velocity) if baseline_digg_velocity is not None else None,
            baseline_updated_at=baseline_updated_at,
            quality_score=float(quality_score) if quality_score is not None else None,
            quality_detail=quality_detail or "",
            quality_updated_at=quality_updated_at,
        )
        db.add(author)
        await db.flush()
        await sync_author_to_discovered(db, sec_uid)

        return author

    author.nickname = _pick_non_empty(author.nickname, nickname)
    author.avatar_url = _pick_non_empty(author.avatar_url, avatar_url)
    author.signature = _pick_non_empty(author.signature, signature)
    author.unique_id = _pick_non_empty(author.unique_id, unique_id)
    author.ip_location = _pick_non_empty(author.ip_location, ip_location)
    author.enterprise_verify_reason = _pick_non_empty(author.enterprise_verify_reason, enterprise_verify_reason)
    author.follower_count = _pick_max(author.follower_count, follower_count)
    author.following_count = _pick_max(author.following_count, following_count)
    author.aweme_count = _pick_max(author.aweme_count, aweme_count)
    author.total_favorited = _pick_max(author.total_favorited, total_favorited)
    author.ip_location = _pick_non_empty(author.ip_location, ip_location)

    if group_name and not (author.group_name or "").strip():
        author.group_name = group_name
    if tags is not None:
        author.tags = tags

    if is_monitoring is True:
        author.is_monitoring = True
    elif is_monitoring is False and author.is_monitoring is None:
        author.is_monitoring = False

    if check_interval_minutes and int(check_interval_minutes) > 0:
        author.check_interval_minutes = int(check_interval_minutes)
    if last_check_at is not None:
        author.last_check_at = last_check_at
    if newest_video_at is not None:
        author.newest_video_at = newest_video_at
    if consecutive_fail_count is not None:
        author.consecutive_fail_count = max(0, int(consecutive_fail_count))
    if baseline_play_rate is not None:
        author.baseline_play_rate = float(baseline_play_rate)
    if baseline_engagement_rate is not None:
        author.baseline_engagement_rate = float(baseline_engagement_rate)
    if baseline_digg_velocity is not None:
        author.baseline_digg_velocity = float(baseline_digg_velocity)
    if baseline_updated_at is not None:
        author.baseline_updated_at = baseline_updated_at
    if quality_score is not None:
        author.quality_score = float(quality_score)
    if quality_detail is not None:
        author.quality_detail = quality_detail
    if quality_updated_at is not None:
        author.quality_updated_at = quality_updated_at

    author.updated_at = datetime.utcnow()
    await sync_author_to_discovered(db, sec_uid)

    return author


async def upsert_video_ssot(
    db: AsyncSession,
    *,
    aweme_id: str,
    author_id: int,
    desc: str = "",
    cover_url: str = "",
    video_url: str = "",
    duration: int = 0,
    digg_count: int = 0,
    comment_count: int = 0,
    share_count: int = 0,
    collect_count: int = 0,
    play_count: int = 0,
    publish_time: Optional[datetime] = None,
    subtitle_url: str = "",
    transcript: str = "",
    transcript_source: str = "",
    comments_fetched_at: Optional[datetime] = None,
    quality_evaluated_at: Optional[datetime] = None,
    content_type_label: str = "",
    content_score: Optional[float] = None,
    effect_metric: Optional[float] = None,
    effect_metric_name: str = "",
    is_quality_work: Optional[bool] = None,
    quality_reason: str = "",
    evaluation_status: str = "",
    viral_score: Optional[float] = None,
    viral_level: str = "",
    anomaly_flag: str = "",
    score_detail: str = "",
    score_updated_at: Optional[datetime] = None,
    independent_monitor: Optional[bool] = None,
    monitor_interval_minutes: Optional[int] = None,
    last_monitored_at: Optional[datetime] = None,
    is_downloaded: Optional[bool] = None,
    download_path: Optional[str] = None,
    content_category: Optional[str] = None,
    has_cta: Optional[bool] = None,
    cta_type: Optional[str] = None,
    estimated_roi_tier: Optional[str] = None,
    is_paid_traffic: Optional[bool] = None,
) -> Video:
    if publish_time is not None and not isinstance(publish_time, datetime):
        try:
            if isinstance(publish_time, (int, float)) and publish_time > 0:
                publish_time = datetime.utcfromtimestamp(float(publish_time))
            else:
                publish_time = None
        except Exception:
            publish_time = None
    result = await db.execute(select(Video).where(Video.aweme_id == aweme_id))
    video = result.scalar_one_or_none()

    if not video:
        video = Video(
            aweme_id=aweme_id,
            author_id=author_id,
            desc=desc or "",
            cover_url=cover_url or "",
            video_url=video_url or "",
            duration=max(0, int(duration or 0)),
            digg_count=max(0, int(digg_count or 0)),
            comment_count=max(0, int(comment_count or 0)),
            share_count=max(0, int(share_count or 0)),
            collect_count=max(0, int(collect_count or 0)),
            play_count=max(0, int(play_count or 0)),
            publish_time=publish_time,
            subtitle_url=subtitle_url or "",
            transcript=transcript or "",
            transcript_source=transcript_source or "",
            comments_fetched_at=comments_fetched_at,
            quality_evaluated_at=quality_evaluated_at,
            content_type_label=content_type_label or "",
            content_score=float(content_score or 0.0),
            effect_metric=float(effect_metric or 0.0),
            effect_metric_name=effect_metric_name or "",
            is_quality_work=bool(is_quality_work) if is_quality_work is not None else False,
            quality_reason=quality_reason or "",
            evaluation_status=evaluation_status or "",
            viral_score=float(viral_score or 0.0),
            viral_level=viral_level or "normal",
            anomaly_flag=anomaly_flag or "none",
            score_detail=score_detail or "",
            score_updated_at=score_updated_at,
            independent_monitor=bool(independent_monitor) if independent_monitor is not None else False,
            monitor_interval_minutes=int(monitor_interval_minutes or 0),
            last_monitored_at=last_monitored_at,
            is_downloaded=bool(is_downloaded) if is_downloaded is not None else False,
            download_path=download_path or "",
            content_category=content_category or "",
            has_cta=bool(has_cta) if has_cta is not None else False,
            cta_type=cta_type or "",
            estimated_roi_tier=estimated_roi_tier or "",
            is_paid_traffic=bool(is_paid_traffic) if is_paid_traffic is not None else False,
        )
        db.add(video)
        await db.flush()

        return video

    if author_id and video.author_id != author_id:
        video.author_id = author_id

    video.desc = _pick_non_empty(video.desc, desc)
    if cover_url:
        video.cover_url = cover_url
    if video_url:
        video.video_url = video_url
    if subtitle_url:
        video.subtitle_url = subtitle_url
    if duration:
        video.duration = max(video.duration or 0, int(duration))

    video.digg_count = _pick_max(video.digg_count, digg_count)
    video.comment_count = _pick_max(video.comment_count, comment_count)
    video.share_count = _pick_max(video.share_count, share_count)
    video.collect_count = _pick_max(video.collect_count, collect_count)
    video.play_count = _pick_max(video.play_count, play_count)

    if publish_time and (video.publish_time is None or publish_time > video.publish_time):
        video.publish_time = publish_time

    incoming_source = (transcript_source or "").lower().strip()
    current_source = (video.transcript_source or "").lower().strip()
    incoming_text = (transcript or "").strip()
    current_text = (video.transcript or "").strip()
    if incoming_text:
        if _TRANSCRIPT_SOURCE_RANK.get(incoming_source, 0) >= _TRANSCRIPT_SOURCE_RANK.get(current_source, 0):
            video.transcript = incoming_text
            video.transcript_source = incoming_source
        elif not current_text:
            video.transcript = incoming_text
            video.transcript_source = incoming_source or current_source

    if comments_fetched_at and (
        video.comments_fetched_at is None or comments_fetched_at > video.comments_fetched_at
    ):
        video.comments_fetched_at = comments_fetched_at

    if content_type_label:
        video.content_type_label = content_type_label
    if content_score is not None:
        video.content_score = float(content_score)
    if effect_metric is not None:
        video.effect_metric = float(effect_metric)
    if effect_metric_name:
        video.effect_metric_name = effect_metric_name
    if is_quality_work is not None:
        video.is_quality_work = bool(is_quality_work)
    if quality_reason:
        video.quality_reason = quality_reason
    if evaluation_status:
        video.evaluation_status = evaluation_status
    if quality_evaluated_at:
        video.quality_evaluated_at = quality_evaluated_at
    if viral_score is not None:
        video.viral_score = float(viral_score)
    if viral_level:
        video.viral_level = viral_level
    if anomaly_flag:
        video.anomaly_flag = anomaly_flag
    if score_detail:
        video.score_detail = score_detail
    if score_updated_at is not None:
        video.score_updated_at = score_updated_at
    if independent_monitor is not None:
        video.independent_monitor = bool(independent_monitor)
    if monitor_interval_minutes is not None:
        video.monitor_interval_minutes = int(monitor_interval_minutes)
    if last_monitored_at is not None:
        video.last_monitored_at = last_monitored_at
    if is_downloaded is not None:
        video.is_downloaded = bool(is_downloaded)
    if download_path is not None:
        video.download_path = download_path
    if content_category is not None:
        video.content_category = content_category
    if has_cta is not None:
        video.has_cta = bool(has_cta)
    if cta_type is not None:
        video.cta_type = cta_type
    if estimated_roi_tier is not None:
        video.estimated_roi_tier = estimated_roi_tier
    if is_paid_traffic is not None:
        video.is_paid_traffic = bool(is_paid_traffic)

    video.updated_at = datetime.utcnow()

    return video


async def sync_author_to_discovered(db: AsyncSession, sec_uid: str) -> Optional[DiscoveredAuthor]:
    """Sync author data from authors table to discovered_authors table.

    Args:
        db: Database session
        sec_uid: Author's sec_uid

    Returns:
        DiscoveredAuthor instance or None if author not found
    """
    result = await db.execute(select(Author).where(Author.sec_uid == sec_uid))
    author = result.scalar_one_or_none()

    if not author:
        return None

    result = await db.execute(select(DiscoveredAuthor).where(DiscoveredAuthor.sec_uid == sec_uid))
    discovered = result.scalar_one_or_none()

    if not discovered:
        discovered = DiscoveredAuthor(sec_uid=sec_uid)
        db.add(discovered)

    # Sync basic fields
    for src_field, dst_field in AUTHOR_TO_DISCOVERED_BASIC_FIELDS.items():
        value = getattr(author, src_field, None)
        if value is not None:
            setattr(discovered, dst_field, value)

    # Sync stats fields
    for src_field, dst_field in AUTHOR_TO_DISCOVERED_STATS_FIELDS.items():
        value = getattr(author, src_field, None)
        if value is not None:
            setattr(discovered, dst_field, value)

    # TODO: Calculate intent ratio when comment analysis is implemented
    # This requires is_intent_comment and author_sec_uid fields in Comment model

    discovered.updated_at = datetime.utcnow()
    await db.flush()

    return discovered


