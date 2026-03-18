"""意向客户筛选服务 – 从评论中筛选出意向用户。"""

import logging
from typing import List, Optional, Dict, Any

from sqlalchemy import select, join
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.comment import Comment
from app.models.video import Video
from app.models.intention_config import IntentionConfig
from app.services.intention_service import IntentionService

logger = logging.getLogger(__name__)


async def _load_all_keywords(db: AsyncSession) -> List[str]:
    """Load all active intention keywords from all industry configs."""
    result = await db.execute(
        select(IntentionConfig).where(IntentionConfig.is_active == True)
    )
    configs = result.scalars().all()
    keywords = []
    for cfg in configs:
        keywords.extend(cfg.get_keywords_list())
    return list(set(keywords))  # deduplicate


async def get_intention_leads(
    db: AsyncSession,
    video_id: Optional[int] = None,
    limit: int = 100,
    offset: int = 0,
) -> Dict[str, Any]:
    """Query comments matching intention keywords.

    Returns a dict with:
      - total: int
      - items: list of lead dicts
    """
    keywords = await _load_all_keywords(db)
    if not keywords:
        return {"total": 0, "items": [], "keywords_count": 0}

    # Load matching comments + video info
    stmt = (
        select(Comment, Video)
        .join(Video, Comment.video_id == Video.id)
    )
    if video_id is not None:
        stmt = stmt.where(Comment.video_id == video_id)

    result = await db.execute(stmt)
    rows = result.all()

    leads = []
    for comment, video in rows:
        if IntentionService.match_intention_keywords(comment.text or "", keywords):
            leads.append({
                "comment_id": comment.comment_id,
                "user_nickname": comment.user_nickname,
                "user_sec_uid": comment.user_sec_uid,
                "comment_text": comment.text,
                "create_time": comment.create_time.isoformat() if comment.create_time else None,
                "ip_location": getattr(comment, "ip_location", ""),
                "digg_count": comment.digg_count,
                "video_id": video.id,
                "aweme_id": video.aweme_id,
                "video_title": (video.desc or "")[:80],
                "douyin_profile_url": f"https://www.douyin.com/user/{comment.user_sec_uid}",
            })

    total = len(leads)
    paginated = leads[offset: offset + limit]

    return {
        "total": total,
        "keywords_count": len(keywords),
        "items": paginated,
    }
