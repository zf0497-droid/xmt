"""Notification center API routes."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, update as sql_update, delete as sql_delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.notification import Notification

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
async def list_notifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    type: Optional[str] = None,
    is_read: Optional[bool] = None,
    db: AsyncSession = Depends(get_db),
):
    """List notifications with optional type and read-status filters."""
    query = select(Notification)
    count_query = select(func.count(Notification.id))

    if type:
        query = query.where(Notification.type == type)
        count_query = count_query.where(Notification.type == type)
    if is_read is not None:
        query = query.where(Notification.is_read == is_read)
        count_query = count_query.where(Notification.is_read == is_read)

    total = (await db.execute(count_query)).scalar() or 0

    query = query.order_by(Notification.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    items = []
    for n in result.scalars().all():
        items.append(_to_dict(n))

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/unread-count")
async def unread_count(db: AsyncSession = Depends(get_db)):
    """Get count of unread notifications, optionally by type."""
    # Total unread
    total = (await db.execute(
        select(func.count(Notification.id)).where(Notification.is_read == False)
    )).scalar() or 0

    # By type
    result = await db.execute(
        select(Notification.type, func.count(Notification.id))
        .where(Notification.is_read == False)
        .group_by(Notification.type)
    )
    by_type = {row[0]: row[1] for row in result.all()}

    return {"total": total, "by_type": by_type}


@router.put("/{notification_id}/read")
async def mark_read(notification_id: int, db: AsyncSession = Depends(get_db)):
    """Mark a single notification as read."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    n = result.scalar_one_or_none()
    if not n:
        raise HTTPException(404, "通知不存在")
    n.is_read = True
    return {"success": True}


@router.put("/read-all")
async def mark_all_read(
    type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Mark all notifications (or all of a specific type) as read."""
    stmt = sql_update(Notification).where(Notification.is_read == False)
    if type:
        stmt = stmt.where(Notification.type == type)
    stmt = stmt.values(is_read=True)
    await db.execute(stmt)
    return {"success": True}


@router.delete("/{notification_id}")
async def delete_notification(notification_id: int, db: AsyncSession = Depends(get_db)):
    """Delete a single notification."""
    result = await db.execute(
        select(Notification).where(Notification.id == notification_id)
    )
    n = result.scalar_one_or_none()
    if not n:
        raise HTTPException(404, "通知不存在")
    await db.delete(n)
    return {"success": True}


@router.delete("")
async def clear_notifications(
    type: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Clear all notifications, optionally filtering by type."""
    stmt = sql_delete(Notification)
    if type:
        stmt = stmt.where(Notification.type == type)
    await db.execute(stmt)
    return {"success": True}


def _to_dict(n: Notification) -> dict:
    return {
        "id": n.id,
        "type": n.type,
        "level": n.level,
        "title": n.title,
        "message": n.message,
        "author_id": n.author_id,
        "video_id": n.video_id,
        "link_url": n.link_url,
        "cover_url": n.cover_url,
        "is_read": n.is_read,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }
