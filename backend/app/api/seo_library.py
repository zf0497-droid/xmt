"""SEO keyword library API routes — CRUD + auto-collect from search data."""

import re
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.seo_keyword_entry import SeoKeywordEntry

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/seo-library", tags=["seo-library"])

VALID_CATEGORIES = {"suggestion", "hashtag", "description_keyword", "related", "manual"}


# ── Request Models ──

class SeoKeywordCreate(BaseModel):
    keyword: str
    category: str = "manual"
    source_search_keyword: str = ""


# ── Endpoints ──

@router.get("")
async def list_seo_keywords(
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort_by: str = Query(default="frequency"),  # frequency / created_at
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    """List SEO keywords with optional filtering."""
    query = select(SeoKeywordEntry)
    count_q = select(func.count(SeoKeywordEntry.id))

    if category and category in VALID_CATEGORIES:
        query = query.where(SeoKeywordEntry.category == category)
        count_q = count_q.where(SeoKeywordEntry.category == category)
    if search:
        query = query.where(SeoKeywordEntry.keyword.contains(search))
        count_q = count_q.where(SeoKeywordEntry.keyword.contains(search))

    total = (await db.execute(count_q)).scalar() or 0

    if sort_by == "frequency":
        query = query.order_by(SeoKeywordEntry.frequency.desc())
    else:
        query = query.order_by(SeoKeywordEntry.created_at.desc())

    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    items = result.scalars().all()

    return {
        "items": [_to_dict(k) for k in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("")
async def create_seo_keyword(
    body: SeoKeywordCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new SEO keyword (manual)."""
    keyword = body.keyword.strip()
    if not keyword:
        raise HTTPException(400, "Keyword cannot be empty")

    # Check duplicate
    existing = (await db.execute(
        select(SeoKeywordEntry).where(
            SeoKeywordEntry.keyword == keyword,
            SeoKeywordEntry.category == (body.category if body.category in VALID_CATEGORIES else "manual"),
        )
    )).scalar_one_or_none()

    if existing:
        # Increment frequency instead of creating duplicate
        existing.frequency += 1
        await db.flush()
        return _to_dict(existing)

    entry = SeoKeywordEntry(
        keyword=keyword,
        category=body.category if body.category in VALID_CATEGORIES else "manual",
        source_search_keyword=body.source_search_keyword,
        is_manual=True,
        frequency=1,
    )
    db.add(entry)
    await db.flush()
    return _to_dict(entry)


@router.delete("/clear-all")
async def clear_all_seo_keywords(
    category: Optional[str] = Query(default=None),
):
    """Delete all SEO keywords, optionally filtered by category. Retries on DB lock."""
    import asyncio
    from sqlalchemy import delete as sql_delete
    from app.database import AsyncSessionLocal
    from fastapi.responses import JSONResponse
    for attempt in range(5):
        try:
            async with AsyncSessionLocal() as fresh_db:
                q = sql_delete(SeoKeywordEntry)
                if category and category in VALID_CATEGORIES:
                    q = q.where(SeoKeywordEntry.category == category)
                result = await fresh_db.execute(q)
                await fresh_db.commit()
                category_text = f"{category}类别的" if category else ""
                return {
                    "success": True,
                    "ok": True,
                    "deleted": result.rowcount,
                    "message": f"已清除 {category_text}{result.rowcount} 条SEO关键词"
                }
        except Exception as e:
            if "database is locked" in str(e) and attempt < 4:
                await asyncio.sleep(2 * (attempt + 1))
            else:
                return JSONResponse(
                    status_code=500,
                    content={
                        "success": False,
                        "ok": False,
                        "message": str(e)[:100]
                    }
                )


@router.delete("/{entry_id}")
async def delete_seo_keyword(
    entry_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete an SEO keyword entry."""
    entry = (await db.execute(
        select(SeoKeywordEntry).where(SeoKeywordEntry.id == entry_id)
    )).scalar_one_or_none()
    if not entry:
        raise HTTPException(404, "SEO keyword not found")
    await db.delete(entry)
    return {"ok": True}


@router.post("/auto-collect")
async def auto_collect_from_history(
    db: AsyncSession = Depends(get_db),
):
    """Manually trigger auto-collection of SEO keywords from historical search data."""
    from app.models.search_result import SearchResult
    from app.models.search_snapshot import SearchSnapshot

    # Get all search result video descriptions
    result = await db.execute(
        select(SearchResult.video_desc, SearchSnapshot.keyword_text)
        .join(SearchSnapshot, SearchResult.snapshot_id == SearchSnapshot.id)
        .where(SearchResult.video_desc != None)
        .where(SearchResult.video_desc != "")
    )
    rows = result.all()

    hashtag_counts: dict[str, dict] = {}  # keyword -> {freq, source}
    for video_desc, keyword_text in rows:
        if not video_desc:
            continue
        # Extract hashtags
        tags = re.findall(r"#([^\s#]+)", video_desc)
        for tag in tags:
            tag = tag.strip()
            if len(tag) < 2 or len(tag) > 30:
                continue
            key = tag.lower()
            if key not in hashtag_counts:
                hashtag_counts[key] = {"keyword": tag, "freq": 0, "source": keyword_text or ""}
            hashtag_counts[key]["freq"] += 1

    # Persist to SeoKeywordEntry (upsert)
    created = 0
    updated = 0
    for key, info in hashtag_counts.items():
        if info["freq"] < 2:
            continue  # Skip very low frequency

        existing = (await db.execute(
            select(SeoKeywordEntry).where(
                SeoKeywordEntry.keyword == info["keyword"],
                SeoKeywordEntry.category == "hashtag",
            )
        )).scalar_one_or_none()

        if existing:
            existing.frequency = info["freq"]
            updated += 1
        else:
            entry = SeoKeywordEntry(
                keyword=info["keyword"],
                category="hashtag",
                source_search_keyword=info["source"],
                frequency=info["freq"],
                is_manual=False,
            )
            db.add(entry)
            created += 1

    await db.flush()
    return {"created": created, "updated": updated, "total_hashtags": len(hashtag_counts)}


@router.get("/stats")
async def seo_keyword_stats(
    db: AsyncSession = Depends(get_db),
):
    """Get counts by category."""
    result = await db.execute(
        select(SeoKeywordEntry.category, func.count(SeoKeywordEntry.id))
        .group_by(SeoKeywordEntry.category)
    )
    counts = {row[0]: row[1] for row in result.all()}
    return {
        "total": sum(counts.values()),
        "by_category": counts,
    }


# ── Helper: called from search stream to auto-persist keywords ──

async def persist_seo_keywords_from_search(
    db: AsyncSession,
    search_keyword: str,
    suggestions: list[str] = None,
    related_keywords: list[str] = None,
    hashtags: list[str] = None,
    description_keywords: list[dict] = None,
):
    """Auto-persist keywords collected during a search session.

    description_keywords: list of {"word": str, "count": int} dicts for high-freq words.
    """
    entries_to_add = []

    for kw_list, category in [
        (suggestions or [], "suggestion"),
        (related_keywords or [], "related"),
        (hashtags or [], "hashtag"),
    ]:
        for kw in kw_list:
            kw = kw.strip()
            if not kw or len(kw) < 2:
                continue

            existing = (await db.execute(
                select(SeoKeywordEntry).where(
                    SeoKeywordEntry.keyword == kw,
                    SeoKeywordEntry.category == category,
                )
            )).scalar_one_or_none()

            if existing:
                existing.frequency += 1
            else:
                entries_to_add.append(SeoKeywordEntry(
                    keyword=kw,
                    category=category,
                    source_search_keyword=search_keyword,
                    frequency=1,
                    is_manual=False,
                ))

    # Persist description keywords with frequency from search results
    for dk in (description_keywords or []):
        word = (dk.get("word") or "").strip()
        freq = dk.get("count", 1)
        if not word or len(word) < 2:
            continue

        existing = (await db.execute(
            select(SeoKeywordEntry).where(
                SeoKeywordEntry.keyword == word,
                SeoKeywordEntry.category == "description_keyword",
            )
        )).scalar_one_or_none()

        if existing:
            existing.frequency = max(existing.frequency, freq)
        else:
            entries_to_add.append(SeoKeywordEntry(
                keyword=word,
                category="description_keyword",
                source_search_keyword=search_keyword,
                frequency=freq,
                is_manual=False,
            ))

    for entry in entries_to_add:
        db.add(entry)


def _to_dict(entry: SeoKeywordEntry) -> dict:
    return {
        "id": entry.id,
        "keyword": entry.keyword,
        "category": entry.category,
        "source_search_keyword": entry.source_search_keyword,
        "frequency": entry.frequency,
        "is_manual": entry.is_manual,
        "created_at": entry.created_at.isoformat() if entry.created_at else None,
    }
