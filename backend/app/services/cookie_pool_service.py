"""Cookie Pool Service — manage and rotate multiple Douyin cookies.

Strategy:
  1. Pick the best cookie for the task (search vs monitor)
  2. On failure: mark cookie as degraded, try next
  3. Periodic health checks to detect flagged cookies
  4. Auto-fallback to Playwright when all cookies are blocked for search
"""

import logging
from datetime import datetime
from typing import Optional, List, Tuple

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.cookie_pool import CookieEntry
from app.config import get_cookie

logger = logging.getLogger(__name__)


def _mask_phone(phone: str) -> str:
    """Mask a phone number for display: 138****1234."""
    if not phone or len(phone) < 7:
        return phone
    return phone[:3] + "****" + phone[-4:]


async def get_best_cookie_for_search(db: AsyncSession) -> Optional[str]:
    """Get the best available cookie for search operations.

    Priority:
      1. Global cookie from settings (if set)
      2. Pool cookies with search_ok=True, ordered by priority then fail_count

    Returns cookie string or None.
    """
    # Priority 1: Global cookie from config (always use if available)
    global_cookie = get_cookie()
    if global_cookie:
        return global_cookie

    # Priority 2: Pool cookies
    try:
        result = await db.execute(
            select(CookieEntry)
            .where(CookieEntry.is_active == True, CookieEntry.search_ok == True)
            .order_by(CookieEntry.priority.asc(), CookieEntry.fail_count.asc())
            .limit(1)
        )
        entry = result.scalar_one_or_none()

        if entry:
            try:
                entry.last_used_at = datetime.utcnow()
                await db.flush()
            except Exception:
                logger.debug("Non-critical: failed to update cookie last_used_at")
            return entry.cookie
    except Exception as e:
        logger.warning(f"Cookie pool query failed (db may be locked): {e}")

    return None


async def get_best_cookie_for_search_with_id(
    db: AsyncSession,
) -> Tuple[Optional[str], int, str]:
    """Get the best available cookie for search, returning full context.

    Returns:
        (cookie_str, cookie_id, phone)
        - cookie_id=0 means it's from the global fallback (not from pool)
    """
    try:
        result = await db.execute(
            select(CookieEntry)
            .where(CookieEntry.is_active == True, CookieEntry.search_ok == True)
            .order_by(CookieEntry.priority.asc(), CookieEntry.fail_count.asc())
            .limit(1)
        )
        entry = result.scalar_one_or_none()

        if entry:
            try:
                entry.last_used_at = datetime.utcnow()
                await db.flush()
            except Exception:
                logger.debug("Non-critical: failed to update cookie last_used_at")
            return entry.cookie, entry.id, entry.phone or ""
    except Exception as e:
        logger.warning(f"Cookie pool query failed (db may be locked): {e}")

    return get_cookie(), 0, ""


async def get_best_cookie_for_monitor(db: AsyncSession) -> Optional[str]:
    """Get the best available cookie for monitoring (author posts, comments)."""
    result = await db.execute(
        select(CookieEntry)
        .where(CookieEntry.is_active == True, CookieEntry.monitor_ok == True)
        .order_by(CookieEntry.priority.asc(), CookieEntry.fail_count.asc())
        .limit(1)
    )
    entry = result.scalar_one_or_none()

    if entry:
        entry.last_used_at = datetime.utcnow()
        await db.flush()
        return entry.cookie

    return get_cookie()


async def get_best_cookie_for_monitor_with_id(
    db: AsyncSession,
) -> Tuple[Optional[str], int]:
    """Get the best available cookie for monitoring, returning cookie_id too."""
    result = await db.execute(
        select(CookieEntry)
        .where(CookieEntry.is_active == True, CookieEntry.monitor_ok == True)
        .order_by(CookieEntry.priority.asc(), CookieEntry.fail_count.asc())
        .limit(1)
    )
    entry = result.scalar_one_or_none()

    if entry:
        entry.last_used_at = datetime.utcnow()
        await db.flush()
        return entry.cookie, entry.id

    return get_cookie(), 0


async def report_cookie_failure(db: AsyncSession, cookie_str: str, task: str = "search"):
    """Report a cookie failure (e.g., anti-bot block).

    Increments fail_count and marks search_ok=False after 3 consecutive failures.
    """
    result = await db.execute(
        select(CookieEntry).where(CookieEntry.cookie == cookie_str)
    )
    entry = result.scalar_one_or_none()

    if entry:
        entry.fail_count += 1
        if task == "search" and entry.fail_count >= 3:
            entry.search_ok = False
            logger.warning(f"Cookie '{entry.label}' (id={entry.id}) marked search_blocked after {entry.fail_count} failures")
        elif task == "monitor" and entry.fail_count >= 5:
            entry.monitor_ok = False
        entry.last_search_test = datetime.utcnow()
        await db.flush()


async def report_cookie_success(db: AsyncSession, cookie_str: str, task: str = "search"):
    """Report a cookie success — resets fail_count."""
    result = await db.execute(
        select(CookieEntry).where(CookieEntry.cookie == cookie_str)
    )
    entry = result.scalar_one_or_none()

    if entry:
        entry.fail_count = 0
        entry.success_count += 1
        if task == "search":
            entry.search_ok = True
        elif task == "monitor":
            entry.monitor_ok = True
        entry.last_used_at = datetime.utcnow()
        await db.flush()


async def update_cookie_value(db: AsyncSession, cookie_id: int, new_cookie: str) -> bool:
    """Update the cookie string for an existing pool entry (e.g., after browser re-login).

    Also resets health flags since the cookie is freshly obtained.
    """
    result = await db.execute(select(CookieEntry).where(CookieEntry.id == cookie_id))
    entry = result.scalar_one_or_none()
    if not entry:
        return False

    entry.cookie = new_cookie.strip()
    entry.search_ok = True
    entry.monitor_ok = True
    entry.fail_count = 0
    entry.last_used_at = datetime.utcnow()
    entry.updated_at = datetime.utcnow()
    await db.flush()
    logger.info(f"Cookie pool entry #{cookie_id} '{entry.label}' cookie updated ({len(new_cookie)} chars)")
    return True


async def list_cookies(db: AsyncSession) -> List[dict]:
    """List all cookies with health info (cookie value masked)."""
    result = await db.execute(
        select(CookieEntry).order_by(CookieEntry.priority.asc())
    )
    entries = list(result.scalars().all())

    return [
        {
            "id": e.id,
            "label": e.label,
            "phone": e.phone or "",
            "phone_masked": _mask_phone(e.phone or ""),
            "account_name": e.account_name or "",
            "is_active": e.is_active,
            "search_ok": e.search_ok,
            "monitor_ok": e.monitor_ok,
            "fail_count": e.fail_count,
            "success_count": e.success_count,
            "priority": e.priority,
            "last_used_at": e.last_used_at.isoformat() if e.last_used_at else None,
            "last_search_test": e.last_search_test.isoformat() if e.last_search_test else None,
            "cookie_preview": e.cookie[:40] + "..." if e.cookie else "",
            "cookie_length": len(e.cookie) if e.cookie else 0,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in entries
    ]


async def add_cookie(
    db: AsyncSession, label: str, cookie: str, priority: int = 0,
    phone: str = "", account_name: str = "",
) -> dict:
    """Add a new cookie to the pool."""
    entry = CookieEntry(
        label=label,
        cookie=cookie.strip(),
        phone=phone.strip(),
        account_name=account_name.strip(),
        priority=priority,
        is_active=True,
        search_ok=True,
        monitor_ok=True,
    )
    db.add(entry)
    await db.flush()
    return {"id": entry.id, "label": entry.label, "phone": entry.phone}


async def add_or_update_cookie_by_phone(
    db: AsyncSession, phone: str, cookie: str, label: str = "",
) -> dict:
    """Add a new cookie entry or update existing one matching the phone number.

    Used by browser-login flow: if the phone already exists in the pool,
    update that entry's cookie; otherwise create a new entry.
    """
    if phone:
        result = await db.execute(
            select(CookieEntry).where(CookieEntry.phone == phone)
        )
        existing = result.scalar_one_or_none()
        if existing:
            existing.cookie = cookie.strip()
            existing.search_ok = True
            existing.monitor_ok = True
            existing.fail_count = 0
            existing.last_used_at = datetime.utcnow()
            existing.updated_at = datetime.utcnow()
            if label:
                existing.label = label
            await db.flush()
            logger.info(f"Updated existing pool entry #{existing.id} for phone {_mask_phone(phone)}")
            return {"id": existing.id, "label": existing.label, "phone": existing.phone, "updated": True}

    # No existing entry — create new
    return await add_cookie(db, label or f"账号 {_mask_phone(phone)}", cookie, phone=phone)


async def update_cookie_entry(db: AsyncSession, cookie_id: int, **kwargs) -> Optional[dict]:
    """Update a cookie entry."""
    result = await db.execute(select(CookieEntry).where(CookieEntry.id == cookie_id))
    entry = result.scalar_one_or_none()
    if not entry:
        return None

    for key, value in kwargs.items():
        if hasattr(entry, key):
            setattr(entry, key, value)
    entry.updated_at = datetime.utcnow()
    await db.flush()
    return {"id": entry.id, "label": entry.label}


async def delete_cookie_entry(db: AsyncSession, cookie_id: int) -> bool:
    """Delete a cookie from the pool."""
    result = await db.execute(select(CookieEntry).where(CookieEntry.id == cookie_id))
    entry = result.scalar_one_or_none()
    if entry:
        await db.delete(entry)
        await db.flush()
        return True
    return False


async def reset_all_search_status(db: AsyncSession):
    """Reset all cookies' search_ok to True (e.g., after user updates cookies)."""
    await db.execute(
        update(CookieEntry).values(search_ok=True, fail_count=0)
    )
    await db.flush()


async def get_pool_stats(db: AsyncSession) -> dict:
    """Get cookie pool statistics."""
    result = await db.execute(select(CookieEntry))
    all_entries = list(result.scalars().all())

    return {
        "total": len(all_entries),
        "active": sum(1 for e in all_entries if e.is_active),
        "search_available": sum(1 for e in all_entries if e.is_active and e.search_ok),
        "monitor_available": sum(1 for e in all_entries if e.is_active and e.monitor_ok),
    }
