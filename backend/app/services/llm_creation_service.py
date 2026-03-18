"""LLM content creation service."""

import logging
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.author import Author
from app.models.video import Video

logger = logging.getLogger(__name__)


async def prepare_author_data(db: AsyncSession, author_id: int) -> dict:
    """Prepare author data for LLM analysis.

    Returns all author info and videos for LLM processing.
    """
    author = await db.get(Author, author_id)
    if not author:
        return None

    # Get all videos
    videos_result = await db.execute(
        select(Video).where(Video.author_id == author_id)
        .order_by(Video.publish_time.desc())
    )
    videos = list(videos_result.scalars().all())

    return {
        "author": {
            "nickname": author.nickname,
            "signature": author.signature,
            "follower_count": author.follower_count,
            "aweme_count": author.aweme_count,
            "total_favorited": author.total_favorited,
        },
        "videos": [
            {
                "desc": v.desc,
                "digg_count": v.digg_count,
                "comment_count": v.comment_count,
                "share_count": v.share_count,
                "play_count": v.play_count,
                "publish_time": v.publish_time.isoformat() if v.publish_time else None,
            }
            for v in videos
        ]
    }


async def call_llm_api(data: dict, api_key: str, base_url: str) -> dict:
    """Call external LLM API for content analysis and creation.

    This is a placeholder - actual implementation depends on LLM provider.
    """
    import httpx

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{base_url}/analyze",
                json=data,
                headers={"Authorization": f"Bearer {api_key}"}
            )
            response.raise_for_status()
            return response.json()
    except Exception as e:
        logger.error(f"LLM API call failed: {e}")
        return {"error": str(e)}
