"""数据变化率检测服务 - 用于智能调度"""

import logging
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.video import Video
from app.models.video_metrics_snapshot import VideoMetricsSnapshot

logger = logging.getLogger(__name__)


class ChangeRateDetector:
    """数据变化率检测器"""

    def __init__(self):
        self.high_change_threshold = 0.20  # 20% 变化率视为高变化
        self.low_change_threshold = 0.05   # 5% 变化率视为低变化
        self.zero_change_count = 3         # 连续 3 次无变化视为零变化

    async def calculate_video_change_rate(
        self,
        db: AsyncSession,
        video_id: int,
        time_window_hours: int = 1
    ) -> Optional[Dict[str, Any]]:
        """
        计算视频的数据变化率

        Args:
            db: 数据库会话
            video_id: 视频 ID
            time_window_hours: 时间窗口（小时）

        Returns:
            变化率数据：{
                "play_count_rate": 播放量变化率,
                "digg_count_rate": 点赞变化率,
                "comment_count_rate": 评论变化率,
                "share_count_rate": 分享变化率,
                "overall_rate": 综合变化率,
                "change_level": "high" | "medium" | "low" | "zero"
            }
        """
        try:
            # 获取当前视频数据
            video = await db.get(Video, video_id)
            if not video:
                return None

            # 获取时间窗口前的快照
            time_threshold = datetime.utcnow() - timedelta(hours=time_window_hours)
            result = await db.execute(
                select(VideoMetricsSnapshot)
                .where(
                    and_(
                        VideoMetricsSnapshot.video_id == video_id,
                        VideoMetricsSnapshot.snapshot_at <= time_threshold
                    )
                )
                .order_by(VideoMetricsSnapshot.snapshot_at.desc())
                .limit(1)
            )
            old_snapshot = result.scalar_one_or_none()

            if not old_snapshot:
                # 没有历史数据，无法计算变化率
                return {
                    "play_count_rate": 0.0,
                    "digg_count_rate": 0.0,
                    "comment_count_rate": 0.0,
                    "share_count_rate": 0.0,
                    "overall_rate": 0.0,
                    "change_level": "unknown",
                    "has_history": False
                }

            # 计算各指标变化率
            play_rate = self._calculate_rate(
                old_snapshot.play_count or 0,
                video.play_count or 0
            )
            digg_rate = self._calculate_rate(
                old_snapshot.digg_count or 0,
                video.digg_count or 0
            )
            comment_rate = self._calculate_rate(
                old_snapshot.comment_count or 0,
                video.comment_count or 0
            )
            share_rate = self._calculate_rate(
                old_snapshot.share_count or 0,
                video.share_count or 0
            )

            # 综合变化率（加权平均）
            overall_rate = (
                play_rate * 0.4 +
                digg_rate * 0.3 +
                comment_rate * 0.2 +
                share_rate * 0.1
            )

            # 判断变化等级
            change_level = self._classify_change_level(overall_rate)

            return {
                "play_count_rate": round(play_rate, 4),
                "digg_count_rate": round(digg_rate, 4),
                "comment_count_rate": round(comment_rate, 4),
                "share_count_rate": round(share_rate, 4),
                "overall_rate": round(overall_rate, 4),
                "change_level": change_level,
                "has_history": True,
                "time_window_hours": time_window_hours
            }

        except Exception as e:
            logger.error(f"Error calculating change rate for video {video_id}: {e}")
            return None

    async def detect_viral_video(
        self,
        db: AsyncSession,
        video_id: int
    ) -> bool:
        """
        检测是否为爆款视频

        判断标准：
        1. 播放量 > 100 万
        2. 或 1 小时变化率 > 50%
        3. 或 点赞数 > 10 万

        Args:
            db: 数据库会话
            video_id: 视频 ID

        Returns:
            是否为爆款视频
        """
        try:
            video = await db.get(Video, video_id)
            if not video:
                return False

            # 标准 1: 播放量 > 100 万
            if (video.play_count or 0) > 1_000_000:
                logger.info(f"[Viral] Video {video_id}: play_count > 1M")
                return True

            # 标准 2: 点赞数 > 10 万
            if (video.digg_count or 0) > 100_000:
                logger.info(f"[Viral] Video {video_id}: digg_count > 100K")
                return True

            # 标准 3: 1 小时变化率 > 50%
            change_rate = await self.calculate_video_change_rate(db, video_id, time_window_hours=1)
            if change_rate and change_rate.get("has_history"):
                if change_rate["overall_rate"] > 0.5:
                    logger.info(
                        f"[Viral] Video {video_id}: change_rate={change_rate['overall_rate']:.2%} > 50%"
                    )
                    return True

            return False

        except Exception as e:
            logger.error(f"Error detecting viral video {video_id}: {e}")
            return False

    async def suggest_check_interval(
        self,
        db: AsyncSession,
        video_id: int,
        current_interval_minutes: int
    ) -> int:
        """
        根据变化率建议检查间隔

        Args:
            db: 数据库会话
            video_id: 视频 ID
            current_interval_minutes: 当前检查间隔（分钟）

        Returns:
            建议的检查间隔（分钟）
        """
        try:
            # 检查是否为爆款
            is_viral = await self.detect_viral_video(db, video_id)
            if is_viral:
                # 爆款视频：5 分钟高频监控
                return 5

            # 计算变化率
            change_rate = await self.calculate_video_change_rate(db, video_id, time_window_hours=1)
            if not change_rate or not change_rate.get("has_history"):
                # 没有历史数据，保持当前间隔
                return current_interval_minutes

            overall_rate = change_rate["overall_rate"]
            change_level = change_rate["change_level"]

            # 根据变化等级调整间隔
            if change_level == "high":
                # 高变化率：缩短间隔 50%
                new_interval = max(5, int(current_interval_minutes * 0.5))
                logger.debug(
                    f"[ChangeRate] Video {video_id}: high change ({overall_rate:.2%}), "
                    f"interval {current_interval_minutes} -> {new_interval} min"
                )
                return new_interval

            elif change_level == "low":
                # 低变化率：延长间隔 50%
                new_interval = min(1440, int(current_interval_minutes * 1.5))
                logger.debug(
                    f"[ChangeRate] Video {video_id}: low change ({overall_rate:.2%}), "
                    f"interval {current_interval_minutes} -> {new_interval} min"
                )
                return new_interval

            elif change_level == "zero":
                # 零变化：延长间隔至最大值
                new_interval = 1440  # 24 小时
                logger.debug(
                    f"[ChangeRate] Video {video_id}: zero change, "
                    f"interval {current_interval_minutes} -> {new_interval} min"
                )
                return new_interval

            else:
                # 中等变化率：保持当前间隔
                return current_interval_minutes

        except Exception as e:
            logger.error(f"Error suggesting interval for video {video_id}: {e}")
            return current_interval_minutes

    def _calculate_rate(self, old_value: int, new_value: int) -> float:
        """计算变化率"""
        if old_value == 0:
            return 1.0 if new_value > 0 else 0.0
        return (new_value - old_value) / old_value

    def _classify_change_level(self, rate: float) -> str:
        """分类变化等级"""
        if rate >= self.high_change_threshold:
            return "high"
        elif rate <= self.low_change_threshold:
            if rate == 0.0:
                return "zero"
            return "low"
        else:
            return "medium"


# 全局变化率检测器
_change_rate_detector: Optional[ChangeRateDetector] = None


def get_change_rate_detector() -> ChangeRateDetector:
    """获取全局变化率检测器"""
    global _change_rate_detector
    if _change_rate_detector is None:
        _change_rate_detector = ChangeRateDetector()
    return _change_rate_detector
