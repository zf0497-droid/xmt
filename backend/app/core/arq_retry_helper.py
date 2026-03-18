"""ARQ task retry helper with exponential backoff + random jitter."""

import asyncio
import logging
import random
from datetime import datetime
from typing import Callable, Any
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def retry_with_backoff(
    func: Callable,
    max_retries: int = 3,
    base_delay: float = 5.0,
    *args,
    **kwargs
) -> tuple[bool, Any]:
    """
    Execute function with exponential backoff retry + random jitter.

    Returns:
        (success: bool, result: Any)
    """
    for attempt in range(max_retries):
        try:
            result = await func(*args, **kwargs)
            return True, result
        except Exception as e:
            if attempt < max_retries - 1:
                # 指数退避 + 随机抖动（避免多个任务同时重试）
                delay = base_delay * (2 ** attempt) + random.uniform(1, 5)
                logger.warning(f"第{attempt + 1}次失败，{delay:.1f}秒后重试: {e}")
                await asyncio.sleep(delay)
            else:
                logger.error(f"全部{max_retries}次尝试均失败: {e}")
                return False, str(e)


async def update_entity_retry_count(
    db: AsyncSession,
    entity_type: str,
    entity_id: int,
    success: bool
):
    """Update entity retry count and timestamp."""
    from app.models.author import Author
    from app.models.video import Video
    from sqlalchemy import select

    Model = Author if entity_type == "author" else Video
    result = await db.execute(select(Model).where(Model.id == entity_id))
    entity = result.scalar_one_or_none()

    if entity:
        if success:
            entity.consecutive_fail_count = 0
        else:
            entity.consecutive_fail_count = (entity.consecutive_fail_count or 0) + 1
        entity.last_retry_at = datetime.utcnow()
        await db.commit()
