"""TaskWorker: PostgreSQL-based task queue worker using SELECT FOR UPDATE SKIP LOCKED.

Each worker runs as an asyncio coroutine, claiming and executing tasks from sync_tasks.
LISTEN/NOTIFY provides instant wake-up when new tasks are enqueued.
"""

import asyncio
import random
import logging
import time
from datetime import datetime
from typing import Optional, Callable, Awaitable

import asyncpg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal, engine
from app.models.sync_task import SyncTask
from app.config import settings
from app.services.rate_limiter_service import get_circuit_breaker, get_rate_limiter

logger = logging.getLogger(__name__)

# Task runner registry: task_type → async function(task_id, target_id)
_RUNNERS: dict[str, Callable[[int, int], Awaitable[None]]] = {}


def register_runner(task_type: str, runner: Callable[[int, int], Awaitable[None]]):
    """Register a task runner function."""
    _RUNNERS[task_type] = runner


def _get_runners() -> dict:
    """Lazy-load runners from sync.py to avoid circular imports."""
    if not _RUNNERS:
        from app.api.sync import _RUNNERS as sync_runners
        _RUNNERS.update(sync_runners)
    return _RUNNERS


# ── Claim next task (core queue logic) ──

CLAIM_SQL = text("""
    UPDATE sync_tasks
    SET status = 'running',
        worker_id = :worker_id,
        locked_at = NOW(),
        updated_at = NOW()
    WHERE id = (
        SELECT id FROM sync_tasks
        WHERE status = 'pending'
        ORDER BY priority ASC, stage ASC, created_at ASC
        FOR UPDATE SKIP LOCKED
        LIMIT 1
    )
    RETURNING id, task_type, target_id, target_name, priority, stage, pipeline_id
""")


async def claim_next_task(db: AsyncSession, worker_id: str) -> Optional[dict]:
    """Claim the next pending task using SKIP LOCKED."""
    result = await db.execute(CLAIM_SQL, {"worker_id": worker_id})
    row = result.fetchone()
    if row:
        await db.commit()
        return {
            "id": row[0],
            "task_type": row[1],
            "target_id": row[2],
            "target_name": row[3],
            "priority": row[4],
            "stage": row[5],
            "pipeline_id": row[6],
        }
    return None


async def complete_task(db: AsyncSession, task_id: int, success: bool, error_msg: str = ""):
    """Mark a task as done or failed."""
    status = "done" if success else "failed"
    await db.execute(
        text("""
            UPDATE sync_tasks
            SET status = :status,
                error_msg = :error_msg,
                finished_at = NOW(),
                updated_at = NOW()
            WHERE id = :task_id
        """),
        {"status": status, "error_msg": error_msg, "task_id": task_id},
    )
    await db.commit()


# ── Enqueue helper (replaces ARQ enqueue) ──

async def enqueue_task(
    db: AsyncSession,
    task_type: str,
    target_id: int,
    target_name: str = "",
    priority: int = 100,
    stage: int = 0,
    triggered_by: str = "manual",
    pipeline_id: str = None,
    source_type: str = "",
) -> int:
    """Insert a new task and notify workers via LISTEN/NOTIFY."""
    result = await db.execute(
        text("""
            INSERT INTO sync_tasks (task_type, source_type, target_id, target_name,
                                    status, triggered_by, priority, stage, pipeline_id,
                                    created_at, updated_at)
            VALUES (:task_type, :source_type, :target_id, :target_name,
                    'pending', :triggered_by, :priority, :stage, :pipeline_id,
                    NOW(), NOW())
            RETURNING id
        """),
        {
            "task_type": task_type,
            "source_type": source_type,
            "target_id": target_id,
            "target_name": target_name,
            "triggered_by": triggered_by,
            "priority": priority,
            "stage": stage,
            "pipeline_id": pipeline_id,
        },
    )
    task_id = result.scalar()
    # Notify workers
    await db.execute(text("SELECT pg_notify('new_task', :task_id)"), {"task_id": str(task_id)})
    await db.commit()
    return task_id


# ── Worker loop ──

class TaskWorker:
    """A single task worker coroutine."""

    def __init__(self, worker_id: str):
        self.worker_id = worker_id
        self._stop_event = asyncio.Event()
        self._task: Optional[asyncio.Task] = None

    async def start(self):
        """Start the worker loop."""
        self._task = asyncio.create_task(self._run())
        logger.info(f"[Worker:{self.worker_id}] Started")

    async def stop(self):
        """Stop the worker gracefully."""
        self._stop_event.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=30)
            except asyncio.TimeoutError:
                self._task.cancel()
            logger.info(f"[Worker:{self.worker_id}] Stopped")

    async def _run(self):
        """Main worker loop: claim → execute → repeat."""
        # Set up LISTEN for instant wake-up
        wake_event = asyncio.Event()

        # Extract raw asyncpg DSN from SQLAlchemy engine URL
        # Must use render_as_string to include the actual password (str() redacts it)
        url = engine.url.render_as_string(hide_password=False)
        raw_dsn = url.replace("postgresql+asyncpg://", "postgresql://")

        listener_conn = None
        try:
            listener_conn = await asyncpg.connect(raw_dsn)
            await listener_conn.add_listener("new_task", lambda *_: wake_event.set())
            logger.info(f"[Worker:{self.worker_id}] LISTEN/NOTIFY connected")
        except Exception as e:
            logger.warning(f"[Worker:{self.worker_id}] LISTEN/NOTIFY failed, fallback to polling: {e}")

        try:
            while not self._stop_event.is_set():
                task_info = None
                try:
                    # 检查熔断器
                    cb = get_circuit_breaker()
                    if not cb.can_proceed():
                        logger.info(f"[Worker:{self.worker_id}] 熔断器开启，等待30秒")
                        await asyncio.sleep(30)
                        continue

                    # 检查限流器冷却
                    limiter = get_rate_limiter()
                    if limiter.cooldown_until and time.time() < limiter.cooldown_until:
                        wait = min(limiter.cooldown_until - time.time() + 1, 60)
                        logger.info(f"[Worker:{self.worker_id}] 限流冷却中，等待{wait:.0f}秒")
                        await asyncio.sleep(wait)
                        continue

                    async with AsyncSessionLocal() as db:
                        task_info = await claim_next_task(db, self.worker_id)

                    if task_info:
                        await self._execute_task(task_info)
                        # 请求间隔：在配置范围内随机 + 失败时指数退避
                        delay_min = settings.request_delay_min
                        delay_max = settings.request_delay_max
                        base_delay = delay_min + random.random() * (delay_max - delay_min)
                        # 指数退避：连续失败越多，间隔越长
                        consecutive = cb._consecutive_failures
                        if consecutive > 0:
                            backoff = min(
                                settings.request_backoff_multiplier ** consecutive,
                                settings.request_backoff_max / max(base_delay, 0.1),
                            )
                            delay = min(base_delay * backoff, settings.request_backoff_max)
                        else:
                            delay = base_delay
                        await asyncio.sleep(delay)
                    else:
                        # No tasks available, wait for notification or timeout
                        wake_event.clear()
                        try:
                            await asyncio.wait_for(wake_event.wait(), timeout=5.0)
                        except asyncio.TimeoutError:
                            pass  # Fallback poll every 5s

                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"[Worker:{self.worker_id}] Loop error: {e}", exc_info=True)
                    await asyncio.sleep(5)
        finally:
            if listener_conn:
                try:
                    await listener_conn.close()
                except Exception:
                    pass

    async def _execute_task(self, task_info: dict):
        """Execute a single task."""
        task_id = task_info["id"]
        task_type = task_info["task_type"]
        target_id = task_info["target_id"]

        runners = _get_runners()
        runner = runners.get(task_type)
        if not runner:
            logger.error(f"[Worker:{self.worker_id}] Unknown task_type: {task_type}")
            async with AsyncSessionLocal() as db:
                await complete_task(db, task_id, False, f"unknown task_type: {task_type}")
            return

        logger.info(f"[Worker:{self.worker_id}] Executing {task_type} task#{task_id} target={target_id}")
        pipeline_id = task_info.get("pipeline_id")
        try:
            await runner(task_id, target_id)
            # Runner updates task status internally, but ensure it's marked done
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    text("SELECT status FROM sync_tasks WHERE id = :id"),
                    {"id": task_id},
                )
                row = result.fetchone()
                if row and row[0] == "running":
                    # Runner didn't update status, mark as done
                    await complete_task(db, task_id, True)
        except Exception as e:
            logger.error(f"[Worker:{self.worker_id}] Task#{task_id} failed: {e}", exc_info=True)
            async with AsyncSessionLocal() as db:
                await complete_task(db, task_id, False, str(e)[:500])
            # 失败后用指数退避等待
            consecutive = get_circuit_breaker()._consecutive_failures
            backoff_delay = min(
                settings.request_delay_max * (settings.request_backoff_multiplier ** max(consecutive, 1)),
                settings.request_backoff_max,
            )
            await asyncio.sleep(backoff_delay)

        # Pipeline stage auto-advancement: check if current stage is complete
        if pipeline_id:
            try:
                from app.services.pipeline_service import check_stage_completion
                await check_stage_completion(pipeline_id)
            except Exception as e:
                logger.error(f"[Worker:{self.worker_id}] check_stage_completion error: {e}")


# ── Worker pool management ──

_workers: list[TaskWorker] = []


async def start_workers(count: int = 3):
    """Start N task workers."""
    global _workers
    for i in range(count):
        worker = TaskWorker(f"w{i}")
        await worker.start()
        _workers.append(worker)
    logger.info(f"Started {count} task workers")


async def stop_workers():
    """Stop all task workers."""
    global _workers
    for worker in _workers:
        await worker.stop()
    _workers.clear()
    logger.info("All task workers stopped")
