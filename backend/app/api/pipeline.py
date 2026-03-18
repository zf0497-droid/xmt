"""Pipeline API: start/pause/skip/cancel/status for multi-stage data sync."""

from typing import Optional, List
from fastapi import APIRouter, Depends, Body
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services import pipeline_service

router = APIRouter(prefix="/api/pipeline", tags=["pipeline"])


class StartPipelineRequest(BaseModel):
    author_filter: str = "monitoring"  # monitoring | all | missing
    stages: Optional[List[int]] = None  # [0,1,2,3,4]


@router.post("/start")
async def start_pipeline(
    body: StartPipelineRequest = Body(...),
    db: AsyncSession = Depends(get_db),
):
    """Start a new pipeline run."""
    result = await pipeline_service.start_pipeline(
        db, author_filter=body.author_filter, stages=body.stages,
    )
    return result


@router.get("/list")
async def list_pipelines():
    """List all pipelines."""
    return await pipeline_service.list_pipelines()


@router.get("/{pipeline_id}/status")
async def get_pipeline_status(pipeline_id: str):
    """Get detailed pipeline status with per-stage progress."""
    result = await pipeline_service.get_pipeline_status(pipeline_id)
    if not result:
        return {"error": "Pipeline not found"}
    return result


@router.post("/{pipeline_id}/pause")
async def pause_pipeline(pipeline_id: str):
    ok = await pipeline_service.pause_pipeline(pipeline_id)
    return {"success": ok}


@router.post("/{pipeline_id}/resume")
async def resume_pipeline(pipeline_id: str):
    ok = await pipeline_service.resume_pipeline(pipeline_id)
    return {"success": ok}


@router.post("/{pipeline_id}/cancel")
async def cancel_pipeline(pipeline_id: str):
    return await pipeline_service.cancel_pipeline(pipeline_id)


@router.delete("/{pipeline_id}")
async def delete_pipeline(pipeline_id: str):
    """Delete a pipeline: cancel all pending tasks and remove from history."""
    return await pipeline_service.delete_pipeline(pipeline_id)


@router.post("/{pipeline_id}/skip-stage")
async def skip_stage(pipeline_id: str):
    ok = await pipeline_service.skip_stage(pipeline_id)
    return {"success": ok}


@router.post("/{pipeline_id}/check")
async def check_completion(pipeline_id: str):
    """Manually trigger stage completion check."""
    await pipeline_service.check_stage_completion(pipeline_id)
    status = await pipeline_service.get_pipeline_status(pipeline_id)
    return status or {"error": "Pipeline not found"}
