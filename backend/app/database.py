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
        from app.models.creation_task import CreationTask  # noqa: F401
        from app.models.prompt_template import PromptTemplate, TemplateModule  # noqa: F401
        from app.models.company_profile import CompanyProfileField  # noqa: F401
        from app.models.chat import ChatSession, ChatMessage  # noqa: F401
        from app.models.content_library import ContentCategory, ContentItem  # noqa: F401
        await conn.run_sync(Base.metadata.create_all)

    # Ensure new columns exist on existing tables
    # Each ALTER runs in its own transaction — PG aborts the whole tx on error
    for alter_sql in [
        "ALTER TABLE search_keywords ADD COLUMN search_publish_days INTEGER DEFAULT 0",
        "ALTER TABLE creation_tasks ADD COLUMN template_id INTEGER",
        "ALTER TABLE creation_tasks ADD COLUMN session_id INTEGER",
        "ALTER TABLE creation_tasks ADD COLUMN word_count INTEGER DEFAULT 0",
        "ALTER TABLE content_categories ADD COLUMN updated_at TIMESTAMP DEFAULT NOW()",
        "ALTER TABLE content_items ALTER COLUMN title DROP NOT NULL",
        "ALTER TABLE content_items ALTER COLUMN title SET DEFAULT ''",
        "ALTER TABLE chat_sessions ADD COLUMN model_slot VARCHAR(30) DEFAULT 'default'",
        "ALTER TABLE chat_sessions ADD COLUMN context_turns INTEGER DEFAULT 4",
        "ALTER TABLE chat_messages ADD COLUMN metadata TEXT DEFAULT '{}'",
        "ALTER TABLE chat_sessions ALTER COLUMN template_id DROP NOT NULL",
        "ALTER TABLE prompt_templates ADD COLUMN requires_source BOOLEAN DEFAULT FALSE",
    ]:
        try:
            async with engine.begin() as conn:
                await conn.execute(text(alter_sql))
        except Exception:
            pass  # Column already exists or already altered

    logger.info("Database tables created/verified")
