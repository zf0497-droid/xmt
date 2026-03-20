"""FastAPI application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import create_tables, AsyncSessionLocal
from app.api.router import api_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# Auto-pipeline loop task reference
_auto_loop_task: Optional[asyncio.Task] = None


async def auto_pipeline_loop():
    """Background coroutine: auto-loops the pipeline when enabled."""
    from app.services.pipeline_service import (
        load_auto_config, start_pipeline, is_pipeline_active,
    )

    logger.info("[AutoPipeline] Loop started")
    while True:
        try:
            config = load_auto_config()
            if not config.get("auto_enabled"):
                await asyncio.sleep(10)
                continue

            # Start a pipeline run
            async with AsyncSessionLocal() as db:
                result = await start_pipeline(
                    db,
                    author_filter=config.get("auto_author_filter", "monitoring"),
                    stages=config.get("auto_stages", [0, 1, 2, 3, 4]),
                )

            pipeline_id = result.get("pipeline_id")
            if not pipeline_id:
                logger.warning(f"[AutoPipeline] Could not start pipeline: {result.get('error', 'unknown')}")
                await asyncio.sleep(60)
                continue

            logger.info(f"[AutoPipeline] Started pipeline {pipeline_id}")

            # Wait for pipeline to complete
            while is_pipeline_active(pipeline_id):
                await asyncio.sleep(10)

            logger.info(f"[AutoPipeline] Pipeline {pipeline_id} finished")

            # Wait interval before next round
            interval = config.get("auto_interval_minutes", 30) * 60
            logger.info(f"[AutoPipeline] Waiting {interval // 60} minutes before next round")
            await asyncio.sleep(interval)

        except asyncio.CancelledError:
            logger.info("[AutoPipeline] Loop cancelled")
            break
        except Exception as e:
            logger.error(f"[AutoPipeline] Loop error: {e}", exc_info=True)
            await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    global _auto_loop_task

    logger.info("Starting Douyin Monitor...")
    await create_tables()
    logger.info("Database tables created")

    # 初始化内置提示词
    from app.services.template_service import seed_builtin_templates
    async with AsyncSessionLocal() as db:
        await seed_builtin_templates(db)
        await db.commit()
    logger.info("Builtin prompts seeded")

    # 初始化内置文案分类
    from app.services.content_library_service import seed_builtin_categories
    async with AsyncSessionLocal() as db:
        await seed_builtin_categories(db)
        await db.commit()
    logger.info("Builtin content categories seeded")

    # 初始化企业画像默认字段
    from app.services.company_profile_service import seed_default_fields
    async with AsyncSessionLocal() as db:
        await seed_default_fields(db)
        await db.commit()
    logger.info("Company profile default fields seeded")

    # Clean up stale running tasks from previous crash/restart
    # 重置为 pending 而不是 failed，让 worker 可以重新执行
    from app.models.sync_task import SyncTask
    from sqlalchemy import update
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            update(SyncTask)
            .where(SyncTask.status == "running")
            .values(status="pending", error_msg="", worker_id=None, locked_at=None)
        )
        await db.commit()
        if result.rowcount > 0:
            logger.info(f"Reset {result.rowcount} interrupted tasks to pending")

    # Restore pipeline state from database
    from app.services.pipeline_service import restore_pipelines_from_db
    await restore_pipelines_from_db()

    # Start PostgreSQL task workers
    from app.services.task_worker_service import start_workers, stop_workers
    await start_workers(count=3)
    logger.info("Task workers started (3 workers)")

    # Start auto-pipeline loop
    _auto_loop_task = asyncio.create_task(auto_pipeline_loop())
    logger.info("Auto-pipeline loop started")

    yield

    # Cleanup
    if _auto_loop_task:
        _auto_loop_task.cancel()
        try:
            await _auto_loop_task
        except asyncio.CancelledError:
            pass
        logger.info("Auto-pipeline loop stopped")

    await stop_workers()
    logger.info("Task workers stopped")
    logger.info("Shutdown complete")


from fastapi.responses import JSONResponse as FastAPIJSONResponse
import json

class UTF8JSONResponse(FastAPIJSONResponse):
    def render(self, content) -> bytes:
        content = self._fix_encoding(content)
        return json.dumps(
            content,
            ensure_ascii=False,
            allow_nan=False,
            indent=None,
            separators=(",", ":"),
        ).encode("utf-8")

    def _fix_encoding(self, obj):
        """Recursively fix double-encoded UTF-8 strings."""
        if isinstance(obj, str):
            try:
                return obj.encode('latin-1').decode('utf-8')
            except (UnicodeDecodeError, UnicodeEncodeError):
                return obj
        elif isinstance(obj, dict):
            return {k: self._fix_encoding(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._fix_encoding(item) for item in obj]
        return obj

app = FastAPI(
    title="Douyin Monitor API",
    description="抖音博主爆款监控系统",
    version="3.0.0",
    lifespan=lifespan,
    default_response_class=UTF8JSONResponse,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routes
app.include_router(api_router)


@app.get("/health")
async def health():
    """Health check endpoint."""
    from app.database import engine
    try:
        async with engine.connect() as conn:
            from sqlalchemy import text
            await conn.execute(text("SELECT 1"))
        return {"status": "ok", "service": "douyin-monitor", "db": "connected"}
    except Exception as e:
        return {"status": "degraded", "service": "douyin-monitor", "db": str(e)}


@app.get("/api/system/status")
async def system_status():
    """Get system services status."""
    from app.database import engine
    from sqlalchemy import text

    status = {
        "backend": {"status": "ok", "message": "Backend running"},
        "database": {"status": "unknown", "message": ""},
    }

    # Check PostgreSQL
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        status["database"] = {"status": "ok", "message": "PostgreSQL connected"}
    except Exception as e:
        status["database"] = {"status": "error", "message": str(e)}

    return status
