"""Cookie轮换服务 — 主动轮换策略，避免单Cookie过度使用。

策略：
- 每个Cookie使用1-3次后自动切换下一个
- 失败立即标记降级，切换备用Cookie
- 定期健康检查恢复可用状态

使用方式：
    from app.services.cookie_rotation_service import cookie_manager
    cookie = await cookie_manager.get_cookie()
"""

import logging
import random
from typing import Optional, Tuple
from datetime import datetime

from sqlalchemy import select, update

from app.models.cookie_pool import CookieEntry

logger = logging.getLogger(__name__)

# 每个Cookie的使用次数限制（随机1-3次）
_ROTATION_MIN_USES = 1
_ROTATION_MAX_USES = 3


class CookieRotationManager:
    """Cookie轮换管理器（单例）。"""

    def __init__(self):
        self._cookie_use_counter: dict[int, int] = {}  # {cookie_id: use_count}
        self._current_cookie_id: Optional[int] = None
        self._current_cookie_str: Optional[str] = None

    async def get_cookie(self, task_type: str = "search") -> Optional[str]:
        """获取用于本次请求的Cookie，自动轮换。

        Args:
            task_type: "search" 或 "monitor"

        Returns:
            cookie字符串，如果无可用Cookie返回None
        """
        # 检查当前Cookie是否需要轮换
        should_rotate = False
        if self._current_cookie_id:
            use_count = self._cookie_use_counter.get(self._current_cookie_id, 0)
            # 随机1-3次后轮换
            max_uses = random.randint(_ROTATION_MIN_USES, _ROTATION_MAX_USES)
            if use_count >= max_uses:
                should_rotate = True
                logger.info(
                    f"[CookieRotation] Cookie #{self._current_cookie_id} 已使用{use_count}次，轮换到下一个"
                )

        # 如果需要轮换或没有当前Cookie，从数据库获取
        if should_rotate or not self._current_cookie_id:
            from app.database import AsyncSessionLocal

            async with AsyncSessionLocal() as db:
                cookie_str, cookie_id = await self._fetch_next_cookie(db, task_type)
                if cookie_id > 0:
                    self._current_cookie_id = cookie_id
                    self._current_cookie_str = cookie_str
                    self._cookie_use_counter[cookie_id] = 0
                    logger.info(f"[CookieRotation] 切换到Cookie #{cookie_id}")
                else:
                    logger.warning("[CookieRotation] 无可用Cookie")
                    return None

        # 增加使用计数
        if self._current_cookie_id:
            self._cookie_use_counter[self._current_cookie_id] = (
                self._cookie_use_counter.get(self._current_cookie_id, 0) + 1
            )

        return self._current_cookie_str

    async def _fetch_next_cookie(
        self, db, task_type: str
    ) -> Tuple[Optional[str], int]:
        """从数据库获取下一个可用Cookie。"""
        search_ok_field = (
            CookieEntry.search_ok if task_type == "search" else CookieEntry.monitor_ok
        )

        try:
            result = await db.execute(
                select(CookieEntry)
                .where(CookieEntry.is_active == True, search_ok_field == True)
                .order_by(CookieEntry.priority.asc(), CookieEntry.fail_count.asc())
            )
            available_cookies = list(result.scalars().all())

            if not available_cookies:
                return None, 0

            # 排除当前Cookie，选择下一个
            candidates = [
                c for c in available_cookies if c.id != self._current_cookie_id
            ]
            if not candidates:
                # 只有一个Cookie，继续用
                candidates = available_cookies

            # 选择优先级最高、失败次数最少的
            next_cookie = candidates[0]

            # 更新last_used_at
            next_cookie.last_used_at = datetime.utcnow()
            await db.commit()

            return next_cookie.cookie, next_cookie.id

        except Exception as e:
            logger.error(f"[CookieRotation] 获取Cookie失败: {e}")
            return None, 0

    async def mark_failed(self, cookie_id: Optional[int] = None) -> None:
        """标记Cookie失败。如果不传cookie_id，标记当前Cookie。"""
        target_id = cookie_id or self._current_cookie_id
        if not target_id or target_id <= 0:
            return

        from app.database import AsyncSessionLocal

        async with AsyncSessionLocal() as db:
            try:
                await db.execute(
                    update(CookieEntry)
                    .where(CookieEntry.id == target_id)
                    .values(
                        fail_count=CookieEntry.fail_count + 1,
                        last_fail_at=datetime.utcnow(),
                    )
                )
                await db.commit()
                logger.warning(f"[CookieRotation] Cookie #{target_id} 标记失败")

                # 如果是当前Cookie，强制轮换
                if self._current_cookie_id == target_id:
                    self._current_cookie_id = None
                    self._current_cookie_str = None
                    logger.info(f"[CookieRotation] 强制轮换（Cookie #{target_id} 失败）")

            except Exception as e:
                logger.error(f"[CookieRotation] 标记Cookie失败时出错: {e}")

    async def mark_success(self, cookie_id: Optional[int] = None) -> None:
        """标记Cookie成功。如果不传cookie_id，标记当前Cookie。"""
        target_id = cookie_id or self._current_cookie_id
        if not target_id or target_id <= 0:
            return

        from app.database import AsyncSessionLocal

        async with AsyncSessionLocal() as db:
            try:
                await db.execute(
                    update(CookieEntry)
                    .where(CookieEntry.id == target_id)
                    .values(
                        fail_count=0,
                        last_success_at=datetime.utcnow(),
                    )
                )
                await db.commit()

            except Exception as e:
                logger.error(f"[CookieRotation] 标记Cookie成功时出错: {e}")

    def force_rotation(self) -> None:
        """强制下次请求轮换Cookie（用于手动触发）。"""
        self._current_cookie_id = None
        self._current_cookie_str = None
        logger.info("[CookieRotation] 手动触发Cookie轮换")


# 全局单例
cookie_manager = CookieRotationManager()

