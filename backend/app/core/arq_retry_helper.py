"""ARQ task retry helper with exponential backoff."""

import asyncio
import logging
from datetime import datetime
from typing import Callable, Any
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def retry_with_backoff(
    func: Callable,
    max_retries: int = 3,
    base_delay: float = 2.0,
    *args,
    **kwargs
) -> tuple[bool, Any]:
    """
    Execute function with exponential backoff retry.

    Returns:
        (success: bool, result: Any)
    """
    for attempt in range(max_retries):
        try:
            result = await func(*args, **kwargs)
            return True, result
        except Exception as e:
            if attempt < max_retries - 1:
                delay = base_delay * (2 ** attempt)
                logger.warning(f"Attempt {attempt + 1} failed, retrying in {delay}s: {e}")
                await asyncio.sleep(delay)
            else:
                logger.error(f"All {max_retries} attempts failed: {e}")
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
