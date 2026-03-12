"""Discovery analysis service - analyze search snapshots and save authors."""

import logging
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.author import Author
from app.models.search_snapshot import SearchSnapshot
from app.models.search_result import SearchResult

logger = logging.getLogger(__name__)


async def analyze_snapshot(db: AsyncSession, snapshot_id: int):
    """Analyze search snapshot and save unique authors to Author table, then trigger data refresh."""

    # Get all search results from this snapshot
    result = await db.execute(
        select(SearchResult)
        .where(SearchResult.snapshot_id == snapshot_id)
        .where(SearchResult.author_sec_uid != "")
    )
    search_results = result.scalars().all()

    if not search_results:
        logger.info(f"No results to analyze for snapshot {snapshot_id}")
        return

    # Group by author sec_uid
    authors_data = {}
    for sr in search_results:
        sec_uid = sr.author_sec_uid
        if sec_uid not in authors_data:
            authors_data[sec_uid] = {
                "sec_uid": sec_uid,
                "nickname": sr.author_nickname,
                "avatar_url": sr.author_avatar_url,
                "follower_count": sr.author_follower_count,
            }

    # Save or update authors
    saved_count = 0
    updated_count = 0
    now = datetime.utcnow()

    for sec_uid, data in authors_data.items():
        # Check if author exists
        result = await db.execute(
            select(Author).where(Author.sec_uid == sec_uid)
        )
        existing = result.scalar_one_or_none()

        if existing:
            # Update existing author
            existing.nickname = data["nickname"] or existing.nickname
            existing.avatar_url = data["avatar_url"] or existing.avatar_url
            existing.follower_count = data["follower_count"] or existing.follower_count
            existing.search_discovered = True
            existing.is_monitoring = True  # Enable monitoring for search-discovered authors
            existing.last_seen_at = now
            if not existing.first_seen_at:
                existing.first_seen_at = now
            existing.updated_at = now
            updated_count += 1
        else:
            # Create new author
            new_author = Author(
                sec_uid=sec_uid,
                nickname=data["nickname"],
                avatar_url=data["avatar_url"],
                follower_count=data["follower_count"],
                is_monitoring=False,
                search_discovered=True,
                first_seen_at=now,
                last_seen_at=now,
            )
            db.add(new_author)
            saved_count += 1

    await db.flush()
    logger.info(
        f"Analyzed snapshot {snapshot_id}: "
        f"saved {saved_count} new authors, updated {updated_count} existing authors"
    )

    # Trigger ARQ tasks to fetch complete author data
    from app.core.arq_tasks import enqueue_author_refresh
    refresh_count = 0
    for sec_uid in authors_data.keys():
        try:
            await enqueue_author_refresh(sec_uid)
            refresh_count += 1
        except Exception as e:
            logger.error(f"Failed to enqueue refresh for {sec_uid}: {e}")

    logger.info(f"Enqueued {refresh_count} author refresh tasks for snapshot {snapshot_id}")
