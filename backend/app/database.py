"""Database setup with async SQLAlchemy.

Concurrency strategy for SQLite + WAL:
  - NullPool: each session gets its own connection, no queueing on a single conn
  - WAL mode: readers never block writers and vice-versa
  - busy_timeout: writers queue behind each other for up to 15s instead of failing
  - Short transactions: commit early and often to minimize write-lock hold time
"""

import os
import logging
from sqlalchemy import event
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

logger = logging.getLogger(__name__)

# Ensure the db directory exists
os.makedirs(os.path.dirname(settings.database_url.replace("sqlite+aiosqlite:///", "")), exist_ok=True)

engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    connect_args={"check_same_thread": False},
    poolclass=NullPool,
)


@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragmas(dbapi_conn, connection_record):
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")  # Enable foreign key constraints
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=30000")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA cache_size=-8000")  # 8MB cache per connection
    cursor.execute("PRAGMA encoding='UTF-8'")  # Ensure UTF-8 encoding
    cursor.close()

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
    """Create all tables on startup and apply lightweight migrations."""
    async with engine.begin() as conn:
        from app.models import author, video, metrics, download, viral_config, topic_selection, notification, comment, search_keyword, search_snapshot, search_result, discovered_author, recommendation, company_profile, seo_keyword_entry, intention_config, arq_task_progress  # noqa: F401
        from app.models.discovered_author import BenchmarkConfig  # noqa: F401
        from app.models.pipeline import PipelineConfig, PipelineRun, ContentPerformance  # noqa: F401
        from app.models.demand_profile import DemandProfile  # noqa: F401
        from app.models.author_discovery_config import AuthorDiscoveryConfig  # noqa: F401
        from app.models.cookie_pool import CookieEntry  # noqa: F401
        await conn.run_sync(Base.metadata.create_all)

    # Lightweight column migrations for existing tables (SQLite ALTER TABLE ADD COLUMN)
    await _migrate_columns()


async def _migrate_columns():
    """Add missing columns to existing tables (safe to re-run)."""
    migrations = [
        # videos table - new columns
        ("videos", "anomaly_flag", "VARCHAR(30) DEFAULT 'none'"),
        ("videos", "score_detail", "TEXT DEFAULT ''"),
        # videos table - independent monitoring
        ("videos", "independent_monitor", "BOOLEAN DEFAULT 0"),
        ("videos", "monitor_interval_minutes", "INTEGER DEFAULT 0"),
        ("videos", "last_monitored_at", "DATETIME"),
        # authors table - baseline cache
        ("authors", "baseline_play_rate", "FLOAT"),
        ("authors", "baseline_engagement_rate", "FLOAT"),
        ("authors", "baseline_digg_velocity", "FLOAT"),
        ("authors", "baseline_updated_at", "DATETIME"),
        # authors table - quality score
        ("authors", "quality_score", "FLOAT"),
        ("authors", "quality_detail", "TEXT DEFAULT ''"),
        ("authors", "quality_updated_at", "DATETIME"),
        # viral_configs table - interaction weights
        ("viral_configs", "interaction_weight_digg", "FLOAT DEFAULT 5.0"),
        ("viral_configs", "interaction_weight_comment", "FLOAT DEFAULT 10.0"),
        ("viral_configs", "interaction_weight_share", "FLOAT DEFAULT 2.5"),
        ("viral_configs", "interaction_weight_collect", "FLOAT DEFAULT 2.5"),
        # videos table - comments cache timestamp
        ("videos", "comments_fetched_at", "DATETIME"),
        # search_keywords - schedule_minutes (replaces schedule_hours)
        ("search_keywords", "schedule_minutes", "INTEGER DEFAULT 720"),
        # === Phase 1.1: Video content classification ===
        ("videos", "content_category", "VARCHAR(30) DEFAULT ''"),
        ("videos", "has_cta", "BOOLEAN DEFAULT 0"),
        ("videos", "cta_type", "VARCHAR(30) DEFAULT ''"),
        ("videos", "estimated_roi_tier", "VARCHAR(1) DEFAULT ''"),
        ("videos", "is_paid_traffic", "BOOLEAN DEFAULT 0"),
        # === Phase 1.2: Framework analysis ===
        ("content_analyses", "framework_type", "VARCHAR(30) DEFAULT ''"),
        ("content_analyses", "framework_analysis", "TEXT DEFAULT ''"),
        # === Phase 1.3: Deep profile dimensions ===
        ("discovered_authors", "like_follower_ratio", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "viral_hit_rate", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "update_frequency", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "monetization_type", "VARCHAR(30) DEFAULT ''"),
        ("discovered_authors", "content_matrix", "TEXT DEFAULT ''"),
        ("discovered_authors", "growth_trend", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "like_ratio_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "viral_rate_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "activity_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "growth_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "monetization_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "matrix_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "total_favorited", "INTEGER DEFAULT 0"),
        ("discovered_authors", "aweme_count", "INTEGER DEFAULT 0"),
        # === Demand-driven author match scoring ===
        ("discovered_authors", "demand_match_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "content_alignment_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "conversion_power_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "viral_reproduction_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "low_fan_viral_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "engagement_quality_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "update_activity_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "negative_filter_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "demand_match_label", "VARCHAR(20) DEFAULT ''"),
        ("discovered_authors", "demand_match_reason", "TEXT DEFAULT ''"),
        ("discovered_authors", "demand_profile_id", "INTEGER"),
        ("discovered_authors", "analyzed_video_count", "INTEGER DEFAULT 0"),
        ("discovered_authors", "deep_analyzed_at", "DATETIME"),
        # === Cookie Pool: phone + account_name ===
        ("cookie_pool", "phone", "VARCHAR(20) DEFAULT ''"),
        ("cookie_pool", "account_name", "VARCHAR(100) DEFAULT ''"),
        # === LLM Intelligence: DemandProfile new fields ===
        ("demand_profiles", "evaluation_window_days", "INTEGER DEFAULT 30"),
        ("demand_profiles", "min_viral_ratio", "FLOAT DEFAULT 0.2"),
        ("demand_profiles", "quality_eval_instructions", "TEXT DEFAULT ''"),
        # === LLM Intelligence: DiscoveredAuthor intent & filter fields ===
        ("discovered_authors", "intent_comment_ratio", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "conversion_power_index", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "intent_comment_summary", "TEXT DEFAULT ''"),
        ("discovered_authors", "filter_result", "VARCHAR(20) DEFAULT ''"),
        # === LLM Intelligence: SearchKeyword tracking fields ===
        ("search_keywords", "keyword_source", "VARCHAR(20) DEFAULT 'manual'"),
        ("search_keywords", "keyword_category", "VARCHAR(20) DEFAULT 'core'"),
        ("search_keywords", "discovered_author_count", "INTEGER DEFAULT 0"),
        ("search_keywords", "high_match_author_count", "INTEGER DEFAULT 0"),
        ("search_keywords", "effectiveness_score", "FLOAT DEFAULT 0.0"),
        ("search_keywords", "parent_keyword_id", "INTEGER"),
        # === Three-dimensional content type classification ===
        ("discovered_authors", "content_type_labels", "TEXT DEFAULT ''"),
        ("discovered_authors", "content_type_primary", "VARCHAR(20) DEFAULT ''"),
        ("discovered_authors", "content_type_manual", "VARCHAR(20) DEFAULT ''"),
        # Marketing type metrics
        ("discovered_authors", "marketing_viral_ratio", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "marketing_intent_density", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "marketing_cta_rate", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "marketing_score", "FLOAT DEFAULT 0.0"),
        # IP building type metrics
        ("discovered_authors", "ip_positive_viral_ratio", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "ip_positive_density", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "ip_engagement_depth", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "ip_score", "FLOAT DEFAULT 0.0"),
        # Traffic type metrics
        ("discovered_authors", "traffic_viral_ratio", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "traffic_rank_performance", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "traffic_avg_engagement", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "traffic_score", "FLOAT DEFAULT 0.0"),
        # Activity analysis
        ("discovered_authors", "publish_frequency_avg", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "publish_frequency_recent", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "activity_status", "VARCHAR(20) DEFAULT ''"),
        # Industry track
        ("discovered_authors", "industry_track", "VARCHAR(50) DEFAULT ''"),
        # Video: three-dimensional content type
        ("videos", "content_type_label", "VARCHAR(20) DEFAULT ''"),
        ("videos", "content_type_confidence", "FLOAT DEFAULT 0.0"),
        ("videos", "industry_track", "VARCHAR(50) DEFAULT ''"),
        ("videos", "video_type_tag", "VARCHAR(50) DEFAULT ''"),
        # DemandProfile: three-dimensional configuration
        ("demand_profiles", "target_content_types", "TEXT DEFAULT '[\"marketing\"]'"),
        ("demand_profiles", "marketing_window_days", "INTEGER DEFAULT 30"),
        ("demand_profiles", "ip_window_days", "INTEGER DEFAULT 60"),
        ("demand_profiles", "traffic_window_days", "INTEGER DEFAULT 14"),
        ("demand_profiles", "marketing_viral_threshold", "FLOAT DEFAULT 0.2"),
        ("demand_profiles", "ip_viral_threshold", "FLOAT DEFAULT 0.15"),
        ("demand_profiles", "traffic_viral_threshold", "FLOAT DEFAULT 0.1"),
        ("demand_profiles", "traffic_top_n_percent", "INTEGER DEFAULT 10"),
        ("demand_profiles", "marketing_top_n_percent", "INTEGER DEFAULT 10"),
        ("demand_profiles", "ip_top_n_percent", "INTEGER DEFAULT 10"),
        ("demand_profiles", "max_inactive_days", "INTEGER DEFAULT 50"),
        # === SearchKeyword: last execution result fields ===
        ("search_keywords", "last_search_success", "BOOLEAN"),
        ("search_keywords", "last_search_video_count", "INTEGER DEFAULT 0"),
        ("search_keywords", "last_search_author_count", "INTEGER DEFAULT 0"),
        # === Authors: adaptive monitoring columns ===
        ("authors", "newest_video_at", "DATETIME"),
        ("authors", "consecutive_fail_count", "INTEGER DEFAULT 0"),
        # === New evaluation system: Comment intent persistence ===
        ("comments", "intent_category", "VARCHAR(20) DEFAULT ''"),
        ("comments", "intent_confidence", "FLOAT DEFAULT 0.0"),
        ("comments", "intent_classified_at", "DATETIME"),
        # === New evaluation system: Video quality evaluation persistence ===
        ("videos", "quality_evaluated_at", "DATETIME"),
        ("videos", "content_score", "FLOAT DEFAULT 0.0"),
        ("videos", "effect_metric", "FLOAT DEFAULT 0.0"),
        ("videos", "effect_metric_name", "VARCHAR(30) DEFAULT ''"),
        ("videos", "is_quality_work", "BOOLEAN DEFAULT 0"),
        ("videos", "quality_reason", "TEXT DEFAULT ''"),
        ("videos", "evaluation_status", "VARCHAR(20) DEFAULT ''"),
        # === New evaluation system: Recommendation new fields ===
        ("recommendations", "content_type", "VARCHAR(20) DEFAULT ''"),
        ("recommendations", "content_score", "FLOAT DEFAULT 0.0"),
        ("recommendations", "effect_metric", "FLOAT DEFAULT 0.0"),
        ("recommendations", "effect_metric_name", "VARCHAR(30) DEFAULT ''"),
        ("recommendations", "is_quality_work", "BOOLEAN DEFAULT 0"),
        ("recommendations", "quality_reason", "TEXT DEFAULT ''"),
        # === New evaluation system: DemandProfile baselines + top% filter ===
        ("demand_profiles", "content_quality_baseline", "FLOAT DEFAULT 6.0"),
        ("demand_profiles", "marketing_intent_baseline", "FLOAT DEFAULT 0.05"),
        ("demand_profiles", "ip_stickiness_baseline", "FLOAT DEFAULT 0.1"),
        ("demand_profiles", "traffic_engagement_baseline", "FLOAT DEFAULT 5000.0"),
        ("demand_profiles", "analysis_top_percent", "FLOAT DEFAULT 15.0"),
        ("demand_profiles", "min_analysis_count", "INTEGER DEFAULT 10"),
        ("demand_profiles", "max_analysis_count", "INTEGER DEFAULT 50"),
        # === New evaluation system: DiscoveredAuthor quality work metrics ===
        ("discovered_authors", "quality_work_count", "INTEGER DEFAULT 0"),
        ("discovered_authors", "quality_work_ratio", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "avg_content_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "avg_effect_metric", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "quality_evaluated_at", "DATETIME"),
        # === Funnel selection state ===
        ("discovered_authors", "auto_selected", "BOOLEAN DEFAULT 0"),
        ("discovered_authors", "funnel_score", "FLOAT DEFAULT 0.0"),
        ("discovered_authors", "funnel_selected_at", "DATETIME"),
        # === Funnel analysis window ===
        ("demand_profiles", "analysis_window_days", "INTEGER DEFAULT 30"),
        # === Recommendation source tracking ===
        ("recommendations", "source", "VARCHAR(20) DEFAULT 'quality'"),
        # === Media production: asset library fields ===
        ("media_tasks", "name", "VARCHAR(200) DEFAULT ''"),
        ("media_tasks", "category", "VARCHAR(50) DEFAULT ''"),
        ("media_tasks", "tags", "TEXT DEFAULT ''"),
        ("media_tasks", "is_archived", "BOOLEAN DEFAULT 0"),
        ("media_tasks", "notes", "TEXT DEFAULT ''"),
        # === Avatar profiles: full schema columns ===
        ("avatar_profiles", "description", "TEXT DEFAULT ''"),
        ("avatar_profiles", "video_path", "VARCHAR(500) DEFAULT ''"),
        ("avatar_profiles", "thumbnail_path", "VARCHAR(500) DEFAULT ''"),
        ("avatar_profiles", "background_color", "VARCHAR(20) DEFAULT '#00FF00'"),
        ("avatar_profiles", "resolution", "VARCHAR(20) DEFAULT '1080x1920'"),
        ("avatar_profiles", "tags", "TEXT DEFAULT ''"),
        ("avatar_profiles", "is_active", "BOOLEAN DEFAULT 1"),
        ("avatar_profiles", "updated_at", "DATETIME"),
        # === Voice profiles: clone cache fields ===
        ("voice_profiles", "clone_voice_id", "VARCHAR(200) DEFAULT ''"),
        ("voice_profiles", "clone_provider", "VARCHAR(30) DEFAULT ''"),
        ("voice_profiles", "clone_file_id", "VARCHAR(50) DEFAULT ''"),
        ("voice_profiles", "clone_target_model", "VARCHAR(50) DEFAULT ''"),
        ("voice_profiles", "clone_status", "VARCHAR(20) DEFAULT ''"),
        ("voice_profiles", "clone_error", "TEXT DEFAULT ''"),
        ("voice_profiles", "clone_updated_at", "DATETIME"),
        # === Voice profiles: prompt_text + trimmed sample ===
        ("voice_profiles", "prompt_text", "TEXT DEFAULT ''"),
        ("voice_profiles", "trimmed_sample_path", "VARCHAR(500) DEFAULT ''"),
        # === Retry mechanism fields ===
        ("authors", "last_retry_at", "DATETIME"),
        ("videos", "consecutive_fail_count", "INTEGER DEFAULT 0"),
        ("videos", "last_retry_at", "DATETIME"),
    ]
    async with engine.begin() as conn:
        for table, column, col_type in migrations:
            try:
                await conn.execute(
                    __import__("sqlalchemy").text(
                        f"ALTER TABLE {table} ADD COLUMN {column} {col_type}"
                    )
                )
            except Exception:
                pass  # column already exists
