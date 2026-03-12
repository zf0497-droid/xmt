"""ARQ task progress tracking service."""

from datetime import datetime
from typing import Optional
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.arq_task_progress import ArqTaskProgress


async def create_task_progress(
    db: AsyncSession,
    task_id: str,
    task_type: str,
    target_id: str,
    target_name: str = ""
) -> ArqTaskProgress:
    """Create a new task progress record."""
    progress = ArqTaskProgress(
        task_id=task_id,
        task_type=task_type,
        target_id=target_id,
        target_name=target_name,
        status="pending",
        started_at=datetime.utcnow()
    )
    db.add(progress)
    await db.commit()
    await db.refresh(progress)
    return progress


async def update_task_progress(
    db: AsyncSession,
    task_id: str,
    status: Optional[str] = None,
    progress: Optional[float] = None,
    error_message: Optional[str] = None,
    retry_count: Optional[int] = None
) -> Optional[ArqTaskProgress]:
    """Update task progress."""
    result = await db.execute(
        select(ArqTaskProgress).where(ArqTaskProgress.task_id == task_id)
    )
    task = result.scalar_one_or_none()
    if not task:
        return None

    if status:
        task.status = status
        if status == "completed":
            task.completed_at = datetime.utcnow()
            task.progress = 100.0
    if progress is not None:
        task.progress = progress
    if error_message is not None:
        task.error_message = error_message
    if retry_count is not None:
        task.retry_count = retry_count

    await db.commit()
    await db.refresh(task)
    return task


async def get_overall_progress(db: AsyncSession) -> dict:
    """Get overall ARQ progress statistics."""
    # Count by status
    result = await db.execute(
        select(
            ArqTaskProgress.status,
            func.count(ArqTaskProgress.id)
        ).group_by(ArqTaskProgress.status)
    )
    status_counts = dict(result.all())

    # Get running tasks
    running_result = await db.execute(
        select(ArqTaskProgress)
        .where(ArqTaskProgress.status == "running")
        .order_by(ArqTaskProgress.started_at.desc())
        .limit(10)
    )
    running_tasks = running_result.scalars().all()

    total = sum(status_counts.values())
    completed = status_counts.get("completed", 0)

    return {
        "total": total,
        "completed": completed,
        "running": status_counts.get("running", 0),
        "failed": status_counts.get("failed", 0),
        "pending": status_counts.get("pending", 0),
        "overall_progress": round(completed / total * 100, 1) if total > 0 else 0,
        "running_tasks": [
            {
                "task_id": t.task_id,
                "task_type": t.task_type,
                "target_name": t.target_name,
                "progress": t.progress,
                "retry_count": t.retry_count
            }
            for t in running_tasks
        ]
    }
