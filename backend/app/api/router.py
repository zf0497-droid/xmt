"""API router aggregation."""

from fastapi import APIRouter
from app.api.authors import router as authors_router
from app.api.videos import router as videos_router
from app.api.analytics import router as analytics_router
from app.api.settings import router as settings_router
from app.api.notifications import router as notifications_router
from app.api.discovery import router as discovery_router
from app.api.system import router as system_router
from app.api.seo_library import router as seo_library_router
from app.api.intention_config import router as intention_config_router
from app.api.arq_progress import router as arq_progress_router
from app.api.performance import router as performance_router
from app.api.monitor import router as monitor_router
from app.api.sync import router as sync_router
from app.api.intention_leads import router as intention_leads_router
from app.api.pipeline import router as pipeline_router
from app.api.creation import router as creation_router

api_router = APIRouter()
api_router.include_router(authors_router)
api_router.include_router(videos_router)
api_router.include_router(analytics_router)
api_router.include_router(settings_router)
api_router.include_router(notifications_router)
api_router.include_router(discovery_router)
api_router.include_router(system_router)
api_router.include_router(seo_library_router)
api_router.include_router(intention_config_router)
api_router.include_router(arq_progress_router)
api_router.include_router(performance_router, prefix="/performance", tags=["performance"])
api_router.include_router(monitor_router)
api_router.include_router(sync_router)
api_router.include_router(intention_leads_router)
api_router.include_router(pipeline_router)
api_router.include_router(creation_router)
