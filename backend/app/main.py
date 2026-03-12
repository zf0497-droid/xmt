"""FastAPI application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import create_tables
from app.api.router import api_router
from app.services.scheduler_service import start_scheduler, stop_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# Global ARQ worker task
_arq_worker_task = None


async def start_arq_worker():
    """Start ARQ worker in background."""
    from arq import Worker
    from app.core.arq_tasks import WorkerSettings

    logger.info("Starting ARQ worker...")
    worker = Worker(
        functions=WorkerSettings.functions,
        redis_settings=WorkerSettings.redis_settings,
        max_jobs=WorkerSettings.max_jobs,
        job_timeout=WorkerSettings.job_timeout,
        keep_result=WorkerSettings.keep_result,
        max_tries=WorkerSettings.max_tries,
        retry_jobs=WorkerSettings.retry_jobs,
    )

    # Run worker in background task
    global _arq_worker_task
    _arq_worker_task = asyncio.create_task(worker.async_run())
    logger.info("ARQ worker started in background")


async def stop_arq_worker():
    """Stop ARQ worker."""
    global _arq_worker_task
    if _arq_worker_task:
        _arq_worker_task.cancel()
        try:
            await _arq_worker_task
        except asyncio.CancelledError:
            pass
        logger.info("ARQ worker stopped")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    logger.info("Starting Douyin Monitor...")
    await create_tables()
    logger.info("Database tables created")

    # Initialize ARQ pool for task queue
    from app.core.arq_tasks import get_arq_pool
    await get_arq_pool()
    logger.info("ARQ task queue initialized")

    # Start ARQ worker in background
    await start_arq_worker()

    await start_scheduler()
    logger.info("Scheduler started")

    yield

    # Cleanup
    await stop_arq_worker()

    from app.core.arq_tasks import close_arq_pool
    await close_arq_pool()
    logger.info("ARQ pool closed")

    await stop_scheduler()
    logger.info("Shutdown complete")


app = FastAPI(
    title="Douyin Monitor API",
    description="抖音博主爆款监控系统",
    version="2.0.0",
    lifespan=lifespan,
)

# Ensure UTF-8 encoding for JSON responses
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

class UTF8JSONMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        if isinstance(response, JSONResponse):
            response.charset = "utf-8"
        return response

app.add_middleware(UTF8JSONMiddleware)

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
    return {"status": "ok", "service": "douyin-monitor"}


@app.get("/api/system/status")
async def system_status():
    """Get system services status."""
    import redis
    from app.config import settings

    status = {
        "backend": {"status": "ok", "message": "Backend running"},
        "redis": {"status": "unknown", "message": ""},
        "search_server": {"status": "ok", "message": "Integrated in tools/"}
    }

    # Check Redis
    try:
        r = redis.Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT, db=settings.REDIS_DB)
        r.ping()
        status["redis"] = {"status": "ok", "message": "Connected"}
    except Exception as e:
        status["redis"] = {"status": "error", "message": str(e)}

    return status
