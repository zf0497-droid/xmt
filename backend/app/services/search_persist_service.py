"""Search persistence service — saves search results to database for analysis."""

import logging
from datetime import datetime
from typing import List, Dict, Any, Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.search_keyword import SearchKeyword
from app.models.search_snapshot import SearchSnapshot
from app.models.search_result import SearchResult

logger = logging.getLogger(__name__)


async def persist_search_results(
    db: AsyncSession,
    keyword_text: str,
    search_type: str,
    all_items: List[Dict[str, Any]],
    keyword_id: Optional[int] = None,
) -> SearchSnapshot:
    """Persist a complete set of search results as a snapshot.

    Args:
        db: Database session.
        keyword_text: The keyword that was searched.
        search_type: "general" | "video" | "user".
        all_items: Flat list of search result items (video dicts).
        keyword_id: Optional FK to SearchKeyword (for scheduled searches).

    Returns:
        The created SearchSnapshot.
    """
    # Determine unique authors in this batch
    author_uids = set()
    for item in all_items:
        author = item.get("author") or {}
        sec_uid = author.get("sec_uid", "")
        if sec_uid:
            author_uids.add(sec_uid)

    # Find new authors compared to the previous snapshot for the same keyword
    new_count = 0
    prev_snapshot = await _get_previous_snapshot(db, keyword_text)
    if prev_snapshot:
        prev_result = await db.execute(
            select(SearchResult.author_sec_uid)
            .where(SearchResult.snapshot_id == prev_snapshot.id)
        )
        prev_uids = {row for row in prev_result.scalars()}
        new_count = len(author_uids - prev_uids)
    else:
        new_count = len(author_uids)  # First snapshot, all are "new"

    # Create snapshot
    snapshot = SearchSnapshot(
        keyword_id=keyword_id,
        keyword_text=keyword_text,
        search_type=search_type,
        total_results=len(all_items),
        unique_authors=len(author_uids),
        new_authors=new_count,
        searched_at=datetime.utcnow(),
    )
    db.add(snapshot)
    await db.flush()  # Get the snapshot.id

    # Create result items
    for idx, item in enumerate(all_items):
        author = item.get("author") or {}
        stats = item.get("statistics") or item.get("stats") or {}

        # Handle publish_time
        pt = item.get("publish_time") or item.get("create_time")
        publish_dt = None
        if pt:
            try:
                if isinstance(pt, (int, float)):
                    publish_dt = datetime.fromtimestamp(pt)
                elif isinstance(pt, str):
                    publish_dt = datetime.fromisoformat(pt.replace("Z", "+00:00"))
            except Exception:
                pass

        result = SearchResult(
            snapshot_id=snapshot.id,
            position=idx + 1,
            aweme_id=item.get("aweme_id", "") or item.get("id", ""),
            author_sec_uid=author.get("sec_uid", ""),
            author_nickname=author.get("nickname", ""),
            author_avatar_url=author.get("avatar_thumb", {}).get("url_list", [""])[0] if isinstance(author.get("avatar_thumb"), dict) else (author.get("avatar_url", "") or ""),
            author_follower_count=author.get("follower_count", 0) or 0,
            video_desc=item.get("desc", ""),
            digg_count=stats.get("digg_count", 0) or item.get("digg_count", 0) or 0,
            comment_count=stats.get("comment_count", 0) or item.get("comment_count", 0) or 0,
            share_count=stats.get("share_count", 0) or item.get("share_count", 0) or 0,
            collect_count=stats.get("collect_count", 0) or item.get("collect_count", 0) or 0,
            publish_time=publish_dt,
        )
        db.add(result)

    await db.flush()
    logger.info(
        f"Persisted snapshot #{snapshot.id}: keyword='{keyword_text}', "
        f"results={len(all_items)}, authors={len(author_uids)}, new={new_count}"
    )

    if keyword_id:
        kw_result = await db.execute(
            select(SearchKeyword).where(SearchKeyword.id == keyword_id)
        )
        kw = kw_result.scalar_one_or_none()
        if kw:
            kw.last_searched_at = datetime.utcnow()
            kw.last_search_success = True
            kw.last_search_video_count = len(all_items)
            kw.last_search_author_count = len(author_uids)

    return snapshot


async def _get_previous_snapshot(
    db: AsyncSession, keyword_text: str
) -> Optional[SearchSnapshot]:
    """Get the most recent snapshot for a keyword (before the current one)."""
    result = await db.execute(
        select(SearchSnapshot)
        .where(SearchSnapshot.keyword_text == keyword_text)
        .order_by(SearchSnapshot.searched_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()
