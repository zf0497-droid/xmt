"""意向客户 API – 从评论中筛选出意向用户。"""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.intention_lead_service import get_intention_leads

router = APIRouter(prefix="/api/intention-leads", tags=["intention-leads"])


@router.get("")
async def list_intention_leads(
    video_id: Optional[int] = Query(None, description="Filter by video ID"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Get all intention leads, optionally filtered by video."""
    return await get_intention_leads(db, video_id=video_id, limit=limit, offset=offset)


@router.get("/video/{video_id}")
async def list_video_intention_leads(
    video_id: int,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Get intention leads for a specific video."""
    return await get_intention_leads(db, video_id=video_id, limit=limit, offset=offset)
