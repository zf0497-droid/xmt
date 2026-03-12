"""
意向统计服务
基于关键词匹配计算视频和博主的意向率
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.intention_config import IntentionConfig
from app.models.comment import Comment
from app.models.video import Video
from typing import Optional, Dict, List


class IntentionService:
    """意向统计服务"""

    @staticmethod
    def match_intention_keywords(text: str, keywords: List[str]) -> bool:
        """关键词匹配"""
        if not text or not keywords:
            return False
        text_lower = text.lower()
        return any(keyword.lower() in text_lower for keyword in keywords)

    @staticmethod
    async def calculate_video_intention_rate(db: AsyncSession, video_id: int, industry: str) -> Optional[Dict]:
        """计算单个视频的意向率"""
        result = await db.execute(
            select(IntentionConfig).filter(
                IntentionConfig.industry == industry,
                IntentionConfig.is_active == True
            )
        )
        config = result.scalar_one_or_none()

        if not config:
            return None

        keywords = config.get_keywords_list()
        result = await db.execute(select(Comment).filter(Comment.video_id == video_id))
        comments = result.scalars().all()

        if not comments:
            return {"intention_rate": 0.0, "intention_count": 0, "total_count": 0}

        intention_count = sum(1 for c in comments if IntentionService.match_intention_keywords(c.text, keywords))
        total_count = len(comments)
        intention_rate = (intention_count / total_count * 100) if total_count > 0 else 0.0

        return {
            "intention_rate": round(intention_rate, 2),
            "intention_count": intention_count,
            "total_count": total_count
        }

    @staticmethod
    async def calculate_author_intention_rate(db: AsyncSession, author_id: str, industry: str) -> Optional[Dict]:
        """计算博主的平均意向率"""
        result = await db.execute(
            select(IntentionConfig).filter(
                IntentionConfig.industry == industry,
                IntentionConfig.is_active == True
            )
        )
        config = result.scalar_one_or_none()

        if not config:
            return None

        keywords = config.get_keywords_list()
        result = await db.execute(select(Video).filter(Video.author_id == author_id))
        videos = result.scalars().all()

        if not videos:
            return {"intention_rate": 0.0, "video_count": 0, "total_comments": 0, "intention_comments": 0}

        total_comments = 0
        intention_comments = 0

        for video in videos:
            result = await db.execute(select(Comment).filter(Comment.video_id == video.id))
            comments = result.scalars().all()
            total_comments += len(comments)
            intention_comments += sum(1 for c in comments if IntentionService.match_intention_keywords(c.text, keywords))

        intention_rate = (intention_comments / total_comments * 100) if total_comments > 0 else 0.0

        return {
            "intention_rate": round(intention_rate, 2),
            "video_count": len(videos),
            "total_comments": total_comments,
            "intention_comments": intention_comments
        }
