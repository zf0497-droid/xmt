"""Pipeline service: orchestrate multi-stage data sync pipelines.

Pipeline stages:
  0. Keyword search (keyword_search) — discover new authors
  1. Author basic data (author_info)
  2. Video list (video_list)
  3. Video engagement metrics (video_detail)
  4. Comment content (comments)

Each stage creates SyncTasks with the appropriate stage number.
Workers process tasks in order: priority ASC, stage ASC, created_at ASC.
When all tasks of one stage complete, the next stage's tasks are created.

Auto-loop: when enabled, the pipeline automatically restarts after completion.
"""

import os
import json
import uuid
import logging
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.models.author import Author
from app.models.video import Video
from app.models.sync_task import SyncTask
from app.services.task_worker_service import enqueue_task

logger = logging.getLogger(__name__)

# Stage definitions (0-4)
STAGES = {
    0: {"name": "关键词搜索", "task_type": "keyword_search"},
    1: {"name": "博主基础数据", "task_type": "author_info"},
    2: {"name": "作品列表", "task_type": "video_list"},
    3: {"name": "作品互动数据", "task_type": "video_detail"},
    4: {"name": "评论内容", "task_type": "comments"},
}

# In-memory pipeline state (simple for single-instance)
_active_pipelines: dict[str, dict] = {}


async def restore_pipelines_from_db():
    """重启后从数据库 SyncTask 表恢复未完成的管道状态。"""
    async with AsyncSessionLocal() as db:
        # 找出所有有 pipeline_id 且仍有 pending/running 任务的管道
        active_pipe_ids = (await db.execute(
            select(SyncTask.pipeline_id).where(
                SyncTask.pipeline_id.isnot(None),
                SyncTask.status.in_(["pending", "running"]),
            ).distinct()
        )).scalars().all()

        for pid in active_pipe_ids:
            if pid in _active_pipelines:
                continue

            # 查该管道的所有任务，推断 stages、current_stage、author_ids
            tasks = (await db.execute(
                select(SyncTask).where(SyncTask.pipeline_id == pid)
            )).scalars().all()

            if not tasks:
                continue

            # 已创建过任务的阶段
            known_stages = sorted(set(t.stage for t in tasks))

            # 找到还有 pending/running 的最小 stage = current_stage
            pending_stages = sorted(set(
                t.stage for t in tasks if t.status in ("pending", "running")
            ))
            current_stage = pending_stages[0] if pending_stages else known_stages[-1]

            # 恢复完整阶段列表：已知阶段 + 当前阶段之后的所有标准阶段
            auto_cfg = load_auto_config()
            full_stages = auto_cfg.get("auto_stages", [0, 1, 2, 3, 4])
            # 合并：已有的 + 当前及以后的标准阶段
            stages = sorted(set(known_stages) | {s for s in full_stages if s >= current_stage})

            author_ids_set = set()
            for t in tasks:
                if t.task_type in ("author_info", "video_list"):
                    author_ids_set.add(t.target_id)

            # 如果没有从 author 类任务找到 author_ids，从监控博主补充
            if not author_ids_set:
                from app.models.author import Author
                monitoring_ids = (await db.execute(
                    select(Author.id).where(Author.is_monitoring == True)
                )).scalars().all()
                author_ids_set = set(monitoring_ids)

            earliest = min(t.created_at for t in tasks if t.created_at)

            _active_pipelines[pid] = {
                "id": pid,
                "status": "running",
                "stages": stages,
                "current_stage": current_stage,
                "author_count": len(author_ids_set),
                "author_ids": list(author_ids_set),
                "author_filter": "monitoring",
                "started_at": earliest.isoformat(),
                "paused": False,
            }
            logger.info(f"[Pipeline:{pid}] Restored from DB: stages {stages}, current={current_stage}, {len(author_ids_set)} authors")

    if active_pipe_ids:
        logger.info(f"Restored {len(active_pipe_ids)} pipeline(s) from database")


# ── Auto-loop configuration ──────────────────────────────────────────────

_AUTO_CONFIG_FILE = os.path.join(
    os.path.dirname(__file__), "..", "data", "db", "auto_pipeline.json"
)

_DEFAULT_AUTO_CONFIG = {
    "auto_enabled": False,
    "auto_interval_minutes": 30,
    "auto_stages": [0, 1, 2, 3, 4],
    "auto_author_filter": "monitoring",
}


def load_auto_config() -> dict:
    """Load auto-pipeline configuration from persistent file."""
    try:
        abs_path = os.path.abspath(_AUTO_CONFIG_FILE)
        if os.path.exists(abs_path):
            with open(abs_path, "r") as f:
                data = json.load(f)
            return {**_DEFAULT_AUTO_CONFIG, **data}
    except Exception as e:
        logger.warning(f"Failed to load auto-pipeline config: {e}")
    return dict(_DEFAULT_AUTO_CONFIG)


def save_auto_config(config: dict) -> None:
    """Save auto-pipeline configuration to persistent file."""
    try:
        abs_path = os.path.abspath(_AUTO_CONFIG_FILE)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, "w") as f:
            json.dump(config, f, indent=2)
    except Exception as e:
        logger.warning(f"Failed to save auto-pipeline config: {e}")


def get_auto_config() -> dict:
    return load_auto_config()


def update_auto_config(**kwargs) -> dict:
    config = load_auto_config()
    for key, val in kwargs.items():
        if key in _DEFAULT_AUTO_CONFIG and val is not None:
            config[key] = val
    save_auto_config(config)
    return config


# ── Pipeline operations ──────────────────────────────────────────────────

async def start_pipeline(
    db: AsyncSession,
    author_filter: str = "monitoring",
    stages: list[int] = None,
) -> dict:
    """Start a new pipeline run.

    Args:
        author_filter: 'monitoring' | 'all' | 'missing'
        stages: which stages to run (default [0,1,2,3,4])
    """
    if stages is None:
        stages = [0, 1, 2, 3, 4]

    # 禁止多管道并行：检查是否已有运行中的管道
    running = [p for p in _active_pipelines.values() if p["status"] in ("running", "paused")]
    if running:
        return {"error": f"已有管道运行中（{running[0]['id'][-8:]}），请等待完成或取消后再启动", "pipeline_id": None}

    pipeline_id = f"pipe_{uuid.uuid4().hex[:8]}"

    # Get target authors (for stages 1-4)
    stmt = select(Author)
    if author_filter == "monitoring":
        stmt = stmt.where(Author.is_monitoring == True)
    elif author_filter == "missing":
        stmt = stmt.where(Author.follower_count == 0)

    authors = (await db.execute(stmt)).scalars().all()

    # Store pipeline state
    _active_pipelines[pipeline_id] = {
        "id": pipeline_id,
        "status": "running",
        "stages": stages,
        "current_stage": stages[0],
        "author_count": len(authors),
        "author_ids": [a.id for a in authors],
        "author_filter": author_filter,
        "started_at": datetime.utcnow().isoformat(),
        "paused": False,
        "stage_messages": {},  # {stage_num: "跳过原因"}
    }

    # Create tasks for first stage, auto-skip if preconditions not met
    first_stage = stages[0]
    count = await _create_stage_tasks(db, pipeline_id, first_stage, authors)

    if count == 0:
        # 第一个阶段前置条件不满足，自动推进
        await _advance_to_next_stage(pipeline_id, _active_pipelines[pipeline_id], db)

    pipeline = _active_pipelines[pipeline_id]
    logger.info(f"[Pipeline:{pipeline_id}] Started with {len(authors)} authors, stage {pipeline['current_stage']}")

    return {
        "pipeline_id": pipeline_id,
        "status": pipeline["status"],
        "author_count": len(authors),
        "stages": stages,
        "current_stage": pipeline["current_stage"],
        "stage_messages": pipeline.get("stage_messages", {}),
    }


def _set_stage_message(pipeline_id: str, stage: int, msg: str):
    """记录阶段跳过/提示信息。"""
    pipeline = _active_pipelines.get(pipeline_id)
    if pipeline:
        pipeline.setdefault("stage_messages", {})[stage] = msg
    logger.info(f"[Pipeline:{pipeline_id}] Stage {stage}: {msg}")


async def _create_stage_tasks(
    db: AsyncSession,
    pipeline_id: str,
    stage: int,
    authors: list = None,
    author_ids: list[int] = None,
) -> int:
    """Create SyncTasks for a specific pipeline stage.

    Returns 0 if preconditions not met (auto-skip with message).
    """
    stage_info = STAGES.get(stage)
    if not stage_info:
        return 0

    task_type = stage_info["task_type"]
    count = 0

    # ── 前置条件检查 ──
    if stage == 0:
        from app.models.search_keyword import SearchKeyword
        kw_count = (await db.execute(
            select(func.count(SearchKeyword.id)).where(SearchKeyword.is_active == True)
        )).scalar() or 0
        if kw_count == 0:
            _set_stage_message(pipeline_id, stage, "跳过：未配置搜索关键词")
            return 0

    elif stage in (1, 2):
        # 需要有博主
        effective_ids = author_ids or ([a.id for a in authors] if authors else [])
        if not effective_ids:
            _set_stage_message(pipeline_id, stage, "跳过：博主库为空")
            return 0

    elif stage == 3:
        # 需要有视频
        effective_ids = author_ids or ([a.id for a in authors] if authors else [])
        if effective_ids:
            video_count = (await db.execute(
                select(func.count(Video.id)).where(Video.author_id.in_(effective_ids))
            )).scalar() or 0
        else:
            video_count = 0
        if video_count == 0:
            _set_stage_message(pipeline_id, stage, "跳过：无作品数据，请先执行阶段2")
            return 0

    elif stage == 4:
        # 需要有评论数>0的视频
        effective_ids = author_ids or ([a.id for a in authors] if authors else [])
        if effective_ids:
            comment_video_count = (await db.execute(
                select(func.count(Video.id)).where(
                    Video.author_id.in_(effective_ids),
                    Video.comment_count > 0,
                )
            )).scalar() or 0
        else:
            comment_video_count = 0
        if comment_video_count == 0:
            _set_stage_message(pipeline_id, stage, "跳过：无可采集评论的作品")
            return 0

    # ── 创建任务 ──
    if stage == 0:
        # Stage 0: keyword_search — 增量：尊重每个关键词的 schedule_minutes
        from app.models.search_keyword import SearchKeyword
        now = datetime.utcnow()
        result = await db.execute(
            select(SearchKeyword).where(SearchKeyword.is_active == True)
        )
        all_keywords = result.scalars().all()
        keywords = []
        for kw in all_keywords:
            if kw.last_searched_at is None:
                keywords.append(kw)
            elif (now - kw.last_searched_at).total_seconds() >= (kw.schedule_minutes or 720) * 60:
                keywords.append(kw)
            else:
                remaining = (kw.schedule_minutes or 720) - int((now - kw.last_searched_at).total_seconds() / 60)
                _set_stage_message(pipeline_id, stage,
                    f"跳过「{kw.keyword}」：距上次搜索不足{kw.schedule_minutes}分钟（还需{remaining}分钟）")
        if not keywords and all_keywords:
            _set_stage_message(pipeline_id, stage, "跳过：所有关键词均未到搜索间隔")
            return 0
        for kw in keywords:
            await enqueue_task(
                db, task_type, kw.id,
                target_name=kw.keyword,
                priority=100, stage=stage,
                triggered_by="pipeline", pipeline_id=pipeline_id,
            )
            count += 1

    elif stage == 1:
        # Stage 1: author_info for all target authors
        targets = authors or []
        if not targets and author_ids:
            result = await db.execute(select(Author).where(Author.id.in_(author_ids)))
            targets = result.scalars().all()
        for author in targets:
            await enqueue_task(
                db, task_type, author.id,
                target_name=author.nickname or str(author.id),
                priority=100, stage=stage,
                triggered_by="pipeline", pipeline_id=pipeline_id,
            )
            count += 1

    elif stage == 2:
        # Stage 2: video_list for all target authors
        if author_ids is None and authors:
            author_ids = [a.id for a in authors]
        if author_ids:
            result = await db.execute(select(Author).where(Author.id.in_(author_ids)))
            for author in result.scalars().all():
                await enqueue_task(
                    db, task_type, author.id,
                    target_name=author.nickname or str(author.id),
                    priority=100, stage=stage,
                    triggered_by="pipeline", pipeline_id=pipeline_id,
                )
                count += 1

    elif stage == 3:
        # Stage 3: video_detail — 增量：只刷新近期视频
        if author_ids is None and authors:
            author_ids = [a.id for a in authors]
        if author_ids:
            now = datetime.utcnow()
            cutoff_7d = now - timedelta(days=7)
            cutoff_30d = now - timedelta(days=30)
            cutoff_24h = now - timedelta(hours=24)

            result = await db.execute(
                select(Video).where(
                    Video.author_id.in_(author_ids),
                    or_(
                        Video.publish_time >= cutoff_7d,                     # ≤7天：每轮必刷
                        and_(
                            Video.publish_time >= cutoff_30d,                # 7-30天：24h未更新才刷
                            or_(Video.updated_at < cutoff_24h, Video.updated_at.is_(None)),
                        ),
                        Video.publish_time.is_(None),                       # 无发布时间：保底刷一次
                    ),
                )
            )
            for video in result.scalars().all():
                await enqueue_task(
                    db, task_type, video.id,
                    target_name=(video.desc or "")[:50] or video.aweme_id,
                    priority=100, stage=stage,
                    triggered_by="pipeline", pipeline_id=pipeline_id,
                )
                count += 1

    elif stage == 4:
        # Stage 4: comments — 增量：跳过已采集且不需更新的视频
        if author_ids is None and authors:
            author_ids = [a.id for a in authors]
        if author_ids:
            now = datetime.utcnow()
            cutoff_7d = now - timedelta(days=7)
            cutoff_30d = now - timedelta(days=30)
            cutoff_24h = now - timedelta(hours=24)
            cutoff_72h = now - timedelta(hours=72)

            result = await db.execute(
                select(Video).where(
                    Video.author_id.in_(author_ids),
                    Video.comment_count > 0,
                    or_(
                        Video.comments_fetched_at.is_(None),                  # 从未采集
                        and_(Video.publish_time >= cutoff_7d,
                             Video.comments_fetched_at < cutoff_24h),         # ≤7天：24h刷新
                        and_(Video.publish_time >= cutoff_30d,
                             Video.comments_fetched_at < cutoff_72h),         # 7-30天：72h刷新
                    ),
                )
            )
            for video in result.scalars().all():
                await enqueue_task(
                    db, task_type, video.id,
                    target_name=(video.desc or "")[:50] or video.aweme_id,
                    priority=100, stage=stage,
                    triggered_by="pipeline", pipeline_id=pipeline_id,
                )
                count += 1

    return count


async def check_stage_completion(pipeline_id: str):
    """Check if the current stage is complete and advance to the next.

    Retry strategy: after all tasks finish, if there are failures and
    no retry has been done yet, automatically retry failed tasks once
    with a 30s delay.  After the retry round (regardless of outcome),
    advance to the next stage.
    """
    pipeline = _active_pipelines.get(pipeline_id)
    if not pipeline or pipeline["status"] != "running" or pipeline["paused"]:
        return

    current_stage = pipeline["current_stage"]
    stages = pipeline["stages"]

    async with AsyncSessionLocal() as db:
        # Count remaining tasks for current stage
        pending_count = (await db.execute(
            select(func.count(SyncTask.id)).where(
                SyncTask.pipeline_id == pipeline_id,
                SyncTask.stage == current_stage,
                SyncTask.status.in_(["pending", "running"]),
            )
        )).scalar() or 0

        if pending_count > 0:
            return  # Still working

        # All tasks finished — check for failures
        failed_tasks = (await db.execute(
            select(SyncTask).where(
                SyncTask.pipeline_id == pipeline_id,
                SyncTask.stage == current_stage,
                SyncTask.status == "failed",
            )
        )).scalars().all()

        # Track retry state per stage
        retry_key = f"_retried_stage_{current_stage}"

        if failed_tasks and not pipeline.get(retry_key):
            # First round done, have failures, haven't retried yet → auto retry
            pipeline[retry_key] = True
            retry_count = 0
            for task in failed_tasks:
                await enqueue_task(
                    db, task.task_type, task.target_id,
                    target_name=task.target_name or "",
                    priority=100, stage=current_stage,
                    triggered_by="pipeline", pipeline_id=pipeline_id,
                    source_type=task.source_type or "",
                )
                retry_count += 1

            logger.info(
                f"[Pipeline:{pipeline_id}] Stage {current_stage}: "
                f"{len(failed_tasks)} failed, retrying {retry_count} tasks"
            )
            return  # Wait for retry round to finish

        # Either no failures, or retry round is done → advance
        await _advance_to_next_stage(pipeline_id, pipeline, db)


async def _advance_to_next_stage(pipeline_id: str, pipeline: dict, db: AsyncSession):
    """推进到下一个阶段，如果阶段被跳过（0任务）则继续推进。"""
    stages = pipeline["stages"]
    current_idx = stages.index(pipeline["current_stage"])

    while current_idx + 1 < len(stages):
        next_stage = stages[current_idx + 1]
        pipeline["current_stage"] = next_stage

        count = await _create_stage_tasks(
            db, pipeline_id, next_stage,
            author_ids=pipeline["author_ids"],
        )
        logger.info(f"[Pipeline:{pipeline_id}] Advanced to stage {next_stage}, created {count} tasks")

        if count > 0:
            return  # 有任务，等待执行

        # count == 0：前置条件不满足，自动跳过，继续推进
        current_idx += 1

    # 所有阶段都处理完了
    pipeline["status"] = "completed"
    pipeline["completed_at"] = datetime.utcnow().isoformat()
    logger.info(f"[Pipeline:{pipeline_id}] All stages completed")


def is_pipeline_active(pipeline_id: str) -> bool:
    """Check if a pipeline is still running or paused."""
    pipeline = _active_pipelines.get(pipeline_id)
    if not pipeline:
        return False
    return pipeline["status"] in ("running", "paused")


async def get_pipeline_status(pipeline_id: str) -> Optional[dict]:
    """Get current pipeline status with per-stage progress."""
    pipeline = _active_pipelines.get(pipeline_id)
    if not pipeline:
        return None

    async with AsyncSessionLocal() as db:
        stage_progress = {}
        for stage in pipeline["stages"]:
            stage_name = STAGES.get(stage, {}).get("name", f"阶段{stage}")

            total = (await db.execute(
                select(func.count(SyncTask.id)).where(
                    SyncTask.pipeline_id == pipeline_id,
                    SyncTask.stage == stage,
                )
            )).scalar() or 0

            done = (await db.execute(
                select(func.count(SyncTask.id)).where(
                    SyncTask.pipeline_id == pipeline_id,
                    SyncTask.stage == stage,
                    SyncTask.status == "done",
                )
            )).scalar() or 0

            failed = (await db.execute(
                select(func.count(SyncTask.id)).where(
                    SyncTask.pipeline_id == pipeline_id,
                    SyncTask.stage == stage,
                    SyncTask.status == "failed",
                )
            )).scalar() or 0

            stage_progress[stage] = {
                "name": stage_name,
                "total": total,
                "done": done,
                "failed": failed,
                "pending": total - done - failed,
                "progress": round(done / total * 100, 1) if total > 0 else 0,
            }

    return {
        **pipeline,
        "stage_progress": stage_progress,
        "author_ids": None,  # Don't expose full list
        "retrying_stage": next(
            (s for s in pipeline["stages"] if pipeline.get(f"_retried_stage_{s}")),
            None,
        ),
    }


async def list_pipelines() -> list[dict]:
    """List all pipelines (active and completed)."""
    result = []
    for pid, p in _active_pipelines.items():
        result.append({
            "id": pid,
            "status": p["status"],
            "current_stage": p["current_stage"],
            "stages": p["stages"],
            "author_count": p["author_count"],
            "author_filter": p["author_filter"],
            "started_at": p["started_at"],
            "paused": p.get("paused", False),
            "completed_at": p.get("completed_at"),
        })
    return result


async def pause_pipeline(pipeline_id: str) -> bool:
    pipeline = _active_pipelines.get(pipeline_id)
    if not pipeline:
        return False
    pipeline["paused"] = True
    pipeline["status"] = "paused"
    return True


async def resume_pipeline(pipeline_id: str) -> bool:
    pipeline = _active_pipelines.get(pipeline_id)
    if not pipeline:
        return False
    pipeline["paused"] = False
    pipeline["status"] = "running"
    # Check if stage needs advancing
    await check_stage_completion(pipeline_id)
    return True


async def cancel_pipeline(pipeline_id: str) -> dict:
    """Cancel a pipeline and all its pending tasks."""
    pipeline = _active_pipelines.get(pipeline_id)
    if not pipeline:
        return {"error": "Pipeline not found"}

    async with AsyncSessionLocal() as db:
        from sqlalchemy import update
        result = await db.execute(
            update(SyncTask)
            .where(
                SyncTask.pipeline_id == pipeline_id,
                SyncTask.status == "pending",
            )
            .values(status="failed", error_msg="管道已取消")
        )
        await db.commit()
        cancelled = result.rowcount

    pipeline["status"] = "cancelled"
    return {"cancelled_tasks": cancelled}


async def delete_pipeline(pipeline_id: str) -> dict:
    """Delete a pipeline: cancel pending tasks, delete all task records, remove from memory."""
    async with AsyncSessionLocal() as db:
        from sqlalchemy import update, delete
        # 先取消所有 pending 任务
        await db.execute(
            update(SyncTask)
            .where(
                SyncTask.pipeline_id == pipeline_id,
                SyncTask.status.in_(["pending", "running"]),
            )
            .values(status="failed", error_msg="管道已删除", worker_id=None, locked_at=None)
        )
        # 删除该管道的所有任务记录
        result = await db.execute(
            delete(SyncTask).where(SyncTask.pipeline_id == pipeline_id)
        )
        await db.commit()
        deleted = result.rowcount

    # 从内存移除
    _active_pipelines.pop(pipeline_id, None)
    logger.info(f"[Pipeline:{pipeline_id}] Deleted, {deleted} tasks removed")
    return {"deleted_tasks": deleted}


async def skip_stage(pipeline_id: str) -> bool:
    """Skip the current stage and advance to the next."""
    pipeline = _active_pipelines.get(pipeline_id)
    if not pipeline or pipeline["status"] not in ("running", "paused"):
        return False

    current_stage = pipeline["current_stage"]
    stages = pipeline["stages"]

    # Cancel pending tasks for current stage
    async with AsyncSessionLocal() as db:
        from sqlalchemy import update
        await db.execute(
            update(SyncTask)
            .where(
                SyncTask.pipeline_id == pipeline_id,
                SyncTask.stage == current_stage,
                SyncTask.status == "pending",
            )
            .values(status="failed", error_msg="阶段已跳过")
        )
        await db.commit()

    # Advance to next stage
    current_idx = stages.index(current_stage)
    if current_idx + 1 < len(stages):
        next_stage = stages[current_idx + 1]
        pipeline["current_stage"] = next_stage
        pipeline["status"] = "running"
        pipeline["paused"] = False

        async with AsyncSessionLocal() as db:
            await _create_stage_tasks(
                db, pipeline_id, next_stage,
                author_ids=pipeline["author_ids"],
            )
        return True
    else:
        pipeline["status"] = "completed"
        return True
