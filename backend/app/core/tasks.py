"""Background task functions executed by RQ workers."""

import asyncio
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import AsyncSessionLocal
from app.core.crawler import DouyinCrawler
from app.services.entity_ssot_service import upsert_author_ssot, upsert_video_ssot

logger = logging.getLogger(__name__)


def fetch_author_basic_task(sec_uid: str):
    """Fetch author basic info (Tier 2: 1-3s)."""
    asyncio.run(_fetch_author_basic(sec_uid))


async def _fetch_author_basic(sec_uid: str):
    """Async implementation of author basic fetch."""
    async with AsyncSessionLocal() as db:
        try:
            crawler = DouyinCrawler()
            author_data = await crawler.fetch_author_info(sec_uid)
            if author_data:
                await upsert_author_ssot(db, **author_data)
                await db.commit()
                logger.info(f"Fetched author basic: {sec_uid}")
        except Exception as e:
            logger.error(f"Failed to fetch author {sec_uid}: {e}")
            await db.rollback()


def fetch_video_detail_task(aweme_id: str):
    """Fetch video detail (Tier 2: 1-3s)."""
    asyncio.run(_fetch_video_detail(aweme_id))


async def _fetch_video_detail(aweme_id: str):
    """Async implementation of video detail fetch."""
    async with AsyncSessionLocal() as db:
        try:
            crawler = DouyinCrawler()
            video_data = await crawler.fetch_video_detail(aweme_id)
            if video_data:
                await upsert_video_ssot(db, **video_data)
                await db.commit()
                logger.info(f"Fetched video detail: {aweme_id}")
        except Exception as e:
            logger.error(f"Failed to fetch video {aweme_id}: {e}")
            await db.rollback()


def run_post_search_hooks_task(keyword: str, all_items: list, snapshot_id: int, task_id: str):
    """Run post-search hooks in RQ worker."""
    asyncio.run(_run_post_search_hooks(keyword, all_items, snapshot_id, task_id))


async def _run_post_search_hooks(keyword: str, all_items: list, snapshot_id: int, task_id: str):
    """Async implementation of post-search hooks."""
    from app.api.discovery import _run_post_search_hooks_bg
    await _run_post_search_hooks_bg(keyword, all_items, snapshot_id, task_id)
