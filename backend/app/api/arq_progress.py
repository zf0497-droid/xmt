"""ARQ progress monitoring API."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.services import arq_progress_service

router = APIRouter(prefix="/api/arq-progress", tags=["arq-progress"])


@router.get("/overall")
async def get_overall_progress(db: AsyncSession = Depends(get_db)):
    """Get overall ARQ task progress."""
    return await arq_progress_service.get_overall_progress(db)
