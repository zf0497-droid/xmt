"""Webhook push service — sends structured messages to WeChat/Feishu/DingTalk."""

import logging
import httpx

from app.config import settings

logger = logging.getLogger(__name__)


async def push_webhook(title: str, message: str, level: str = "info") -> bool:
    """Push a notification via configured webhook.

    Returns True if successfully sent, False otherwise.
    """
    url = settings.webhook_url
    if not url:
        return False

    webhook_type = settings.webhook_type or "wechat"

    try:
        payload = _build_payload(webhook_type, title, message, level)
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code == 200:
                logger.info(f"Webhook sent: {title}")
                return True
            else:
                logger.warning(f"Webhook failed ({resp.status_code}): {resp.text[:200]}")
                return False
    except Exception as e:
        logger.error(f"Webhook push error: {e}")
        return False


def _build_payload(webhook_type: str, title: str, message: str, level: str) -> dict:
    """Build payload based on webhook platform type."""
    level_emoji = {"info": "ℹ️", "success": "✅", "warning": "⚠️", "error": "❌"}.get(level, "ℹ️")
    content = f"{level_emoji} {title}\n{message}"

    if webhook_type == "feishu":
        return {
            "msg_type": "text",
            "content": {"text": content},
        }
    elif webhook_type == "dingtalk":
        return {
            "msgtype": "text",
            "text": {"content": content},
        }
    else:
        # Default: WeChat Work (企业微信)
        return {
            "msgtype": "text",
            "text": {"content": content},
        }
