"""Database setup with async SQLAlchemy + PostgreSQL (asyncpg).

PostgreSQL advantages over SQLite:
  - MVCC: no write locks, concurrent writes work natively
  - Connection pooling via asyncpg
  - LISTEN/NOTIFY for real-time task queue
  - SELECT FOR UPDATE SKIP LOCKED for priority task queue
"""

import logging
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

logger = logging.getLogger(__name__)

engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    pool_recycle=3600,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db():
    """Dependency: yields a database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def create_tables():
    """Create all tables on startup."""
    async with engine.begin() as conn:
        from app.models import author, video, metrics, download, topic_selection, notification, comment, search_keyword, search_snapshot, search_result, discovered_author, recommendation, seo_keyword_entry, intention_config, arq_task_progress, sync_task  # noqa: F401
        from app.models.discovered_author import BenchmarkConfig  # noqa: F401
        from app.models.pipeline import PipelineConfig, PipelineRun, ContentPerformance  # noqa: F401
        from app.models.cookie_pool import CookieEntry  # noqa: F401
        from app.models.follower_snapshot import FollowerSnapshot  # noqa: F401
        from app.models.author_group import author_groups  # noqa: F401
        from app.models.prompt_module import PromptModule  # noqa: F401
        from app.models.creation_task import CreationTask  # noqa: F401
        await conn.run_sync(Base.metadata.create_all)

    # Ensure new columns exist on existing tables (SQLite ALTER TABLE)
    async with engine.begin() as conn:
        for alter_sql in [
            "ALTER TABLE search_keywords ADD COLUMN search_publish_days INTEGER DEFAULT 0",
        ]:
            try:
                await conn.execute(text(alter_sql))
            except Exception:
                pass  # Column already exists

    logger.info("Database tables created/verified")
