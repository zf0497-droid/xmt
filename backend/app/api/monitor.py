"""监控状态 API - 提供实时监控数据"""

from fastapi import APIRouter, Query
from typing import Dict, Any, List
from datetime import datetime
from sqlalchemy import select, func

from app.database import AsyncSessionLocal
from app.models.author import Author
from app.models.video import Video

router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])


@router.get("/status")
async def get_monitor_status() -> Dict[str, Any]:
    """获取当前监控状态"""
    from app.services.pipeline_service import get_auto_config, list_pipelines
    from app.models.sync_task import SyncTask

    async with AsyncSessionLocal() as db:
        # 统计监控中的博主
        result = await db.execute(
            select(func.count(Author.id)).where(Author.is_monitoring == True)
        )
        monitoring_count = result.scalar() or 0

        # 统计总博主数
        result = await db.execute(select(func.count(Author.id)))
        total_authors = result.scalar() or 0

        # 统计总视频数
        result = await db.execute(select(func.count(Video.id)))
        total_videos = result.scalar() or 0

        # 运行中的任务
        running_count = (await db.execute(
            select(func.count(SyncTask.id)).where(SyncTask.status == "running")
        )).scalar() or 0

        # Auto-pipeline status
        auto_config = get_auto_config()
        pipelines = await list_pipelines()
        active_pipeline = next(
            (p for p in pipelines if p["status"] in ("running", "paused")), None
        )

        return {
            "monitoring_authors": monitoring_count,
            "total_authors": total_authors,
            "total_videos": total_videos,
            "running_tasks": running_count,
            "tasks": [],
            "auto_enabled": auto_config.get("auto_enabled", False),
            "active_pipeline": active_pipeline,
            "timestamp": datetime.utcnow().isoformat()
        }


@router.get("/authors")
async def get_monitored_authors(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100)
) -> Dict[str, Any]:
    """获取监控中的博主列表"""
    async with AsyncSessionLocal() as db:
        offset = (page - 1) * page_size

        result = await db.execute(
            select(Author)
            .where(Author.is_monitoring == True)
            .order_by(Author.last_check_at.desc().nullsfirst())
            .offset(offset)
            .limit(page_size)
        )
        authors = result.scalars().all()

        count_result = await db.execute(
            select(func.count(Author.id)).where(Author.is_monitoring == True)
        )
        total = count_result.scalar() or 0

        now = datetime.utcnow()
        author_list = []
        for author in authors:
            # Determine lifecycle stage from newest_video_at
            lifecycle_stage = "unknown"
            if author.newest_video_at:
                hours_since = (now - author.newest_video_at).total_seconds() / 3600
                if hours_since < 6:
                    lifecycle_stage = "ultra_new"
                elif hours_since < 24:
                    lifecycle_stage = "new"
                elif hours_since < 72:
                    lifecycle_stage = "growth"
                elif hours_since < 168:
                    lifecycle_stage = "stable"
                else:
                    lifecycle_stage = "cold"

            author_list.append({
                "id": author.id,
                "sec_uid": author.sec_uid,
                "nickname": author.nickname,
                "avatar_url": author.avatar_url,
                "follower_count": author.follower_count,
                "aweme_count": author.aweme_count,
                "last_check_at": author.last_check_at.isoformat() if author.last_check_at else None,
                "lifecycle_stage": lifecycle_stage,
                "newest_video_at": author.newest_video_at.isoformat() if author.newest_video_at else None,
            })

        return {
            "authors": author_list,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": (total + page_size - 1) // page_size
            }
        }


@router.get("/queue")
async def get_queue_status() -> Dict[str, Any]:
    """获取任务队列状态"""
    try:
        from app.models.sync_task import SyncTask

        async with AsyncSessionLocal() as db:
            pending = (await db.execute(
                select(func.count(SyncTask.id)).where(SyncTask.status == "pending")
            )).scalar() or 0
            running = (await db.execute(
                select(func.count(SyncTask.id)).where(SyncTask.status == "running")
            )).scalar() or 0

        return {
            "queue_name": "sync_tasks",
            "queue_length": pending,
            "running": running,
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat()
        }
    except Exception as e:
        return {
            "queue_name": "sync_tasks",
            "queue_length": 0,
            "status": "error",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }
