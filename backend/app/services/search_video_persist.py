"""Persist search video results to main Video/Author tables immediately."""

import logging
from datetime import datetime
from typing import Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.entity_ssot_service import upsert_author_ssot, upsert_video_ssot

logger = logging.getLogger(__name__)


async def persist_video_item(db: AsyncSession, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Persist a single search video item to Author and Video tables.
    Returns the database record with ID.
    """
    try:
        author_data = item.get("author") or {}
        sec_uid = author_data.get("sec_uid", "")

        if not sec_uid:
            logger.warning(f"Video {item.get('aweme_id')} has no author sec_uid, skipping")
            return None

        # Log author data for debugging
        logger.info(f"Persisting author {author_data.get('nickname', 'unknown')}: "
                   f"follower_count={author_data.get('follower_count')}, "
                   f"aweme_count={author_data.get('aweme_count')}, "
                   f"total_favorited={author_data.get('total_favorited')}")

        # Extract avatar URL from nested structure
        avatar_url = ""
        if author_data.get("avatar_thumb") and isinstance(author_data["avatar_thumb"], dict):
            url_list = author_data["avatar_thumb"].get("url_list", [])
            if url_list and len(url_list) > 0:
                avatar_url = url_list[0]
        if not avatar_url:
            avatar_url = author_data.get("avatar_url", "")

        # Save author first (force_create=True for search results — new authors should be created)
        author = await upsert_author_ssot(
            db,
            sec_uid=sec_uid,
            nickname=author_data.get("nickname", ""),
            avatar_url=avatar_url,
            follower_count=author_data.get("follower_count", 0) or 0,
            following_count=author_data.get("following_count", 0) or 0,
            aweme_count=author_data.get("aweme_count", 0) or 0,
            total_favorited=author_data.get("total_favorited", 0) or 0,
            ip_location=author_data.get("location", "") or author_data.get("ip_location", ""),
            force_create=True,
        )
        await db.flush()

        # Parse publish_time
        pt = item.get("publish_time") or item.get("create_time")
        publish_dt = None
        if pt:
            try:
                if isinstance(pt, (int, float)):
                    publish_dt = datetime.utcfromtimestamp(pt)
                elif isinstance(pt, str):
                    publish_dt = datetime.fromisoformat(pt.replace("Z", "+00:00"))
            except Exception:
                pass

        # Save video
        stats = item.get("statistics") or item.get("stats") or {}
        video = await upsert_video_ssot(
            db,
            aweme_id=item.get("aweme_id", ""),
            author_id=author.id,
            desc=item.get("desc", ""),
            cover_url=item.get("cover_url", ""),
            video_url=item.get("video_url", ""),
            duration=item.get("duration", 0) or 0,
            digg_count=stats.get("digg_count", 0) or item.get("digg_count", 0) or 0,
            comment_count=stats.get("comment_count", 0) or item.get("comment_count", 0) or 0,
            share_count=stats.get("share_count", 0) or item.get("share_count", 0) or 0,
            collect_count=stats.get("collect_count", 0) or item.get("collect_count", 0) or 0,
            play_count=stats.get("play_count", 0) or item.get("play_count", 0) or 0,
            publish_time=publish_dt,
            # Only pass fields that exist in Video model
            subtitle_url=item.get("subtitle_url", ""),
            transcript=item.get("transcript", ""),
            transcript_source=item.get("transcript_source", ""),
        )
        await db.flush()
        await db.refresh(author)
        await db.refresh(video)

        # Return database record with frontend-compatible structure (flat + nested)
        return {
            "_result_type": "video",
            "id": video.id,
            "aweme_id": video.aweme_id,
            "desc": video.desc,
            "cover_url": video.cover_url,
            "video_url": video.video_url,
            "duration": video.duration,
            "digg_count": video.digg_count,
            "comment_count": video.comment_count,
            "share_count": video.share_count,
            "collect_count": video.collect_count,
            "play_count": video.play_count,
            "publish_time": video.publish_time.isoformat() if video.publish_time else None,
            # Flat author fields for VideoCard
            "author_id": author.id,
            "author_nickname": author.nickname,
            "author_avatar": author.avatar_url,
            "author_follower_count": author.follower_count,
            "author_total_favorited": author.total_favorited,
            "total_video_count": author.aweme_count,
            "author_location": author.ip_location,
            "is_monitoring": author.is_monitoring,
            # Nested author object for searchManager filtering
            "author": {
                "sec_uid": author.sec_uid,
                "nickname": author.nickname,
                "avatar_url": author.avatar_url,
                "is_monitored": author.is_monitoring,
            },
        }

    except Exception as e:
        logger.error(f"Failed to persist video {item.get('aweme_id')}: {e}")
        return None
