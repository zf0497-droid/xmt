"""Unified notification service — single entry point for all system notifications.

Usage:
    await emit_notification(
        db=db,
        type="new_video",
        title="新作品上线",
        message="@张三 发布了新视频「xxx」",
        level="info",
        video_id=123,
        author_id=45,
        link_url="/videos/123",
        cover_url="https://...",
    )
"""

import logging
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification
from app.services.webhook_service import push_webhook

logger = logging.getLogger(__name__)

# Notification types that should also trigger webhook push
WEBHOOK_TYPES = {"new_video", "viral_promotion", "anomaly_alert", "system_error"}


async def emit_notification(
    db: AsyncSession,
    type: str,
    title: str,
    message: str = "",
    level: str = "info",
    author_id: Optional[int] = None,
    video_id: Optional[int] = None,
    link_url: str = "",
    cover_url: str = "",
    push_to_webhook: bool = True,
) -> Notification:
    """Create a notification record and optionally push to webhook."""
    notif = Notification(
        type=type,
        level=level,
        title=title,
        message=message,
        author_id=author_id,
        video_id=video_id,
        link_url=link_url,
        cover_url=cover_url,
    )
    db.add(notif)
    await db.flush()

    # Push to webhook for important types
    if push_to_webhook and type in WEBHOOK_TYPES:
        try:
            await push_webhook(title, message, level)
        except Exception as e:
            logger.warning(f"Webhook push failed for notification '{title}': {e}")

    logger.info(f"Notification emitted: [{type}] {title}")
    return notif
