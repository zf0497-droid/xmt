"""Auto-operation pipeline models — batch production configs, runs, and analytics.

Supports the closed-loop: select topics → generate scripts → TTS → compose → review → publish → track → iterate.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, Float, Boolean, DateTime, ForeignKey

from app.database import Base


class PipelineConfig(Base):
    """Configurable pipeline for automated batch content production."""
    __tablename__ = "pipeline_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False)            # e.g. "每日家装爆款3条"
    description = Column(Text, default="")

    # Source configuration
    source_type = Column(String(30), default="auto_learn")
    # auto_learn / benchmark_hot / keyword_topic / asset_rewrite
    source_benchmark_ids = Column(Text, default="[]")     # JSON: [author_id, ...]
    source_keywords = Column(Text, default="[]")          # JSON: ["全屋定制", ...]
    source_asset_ids = Column(Text, default="[]")         # JSON: [asset_id, ...]

    # Production settings
    daily_output_count = Column(Integer, default=3)       # How many videos per run
    variant_count = Column(Integer, default=2)            # Script variants per topic
    creation_mode = Column(String(30), default="auto_learn")  # Creation engine mode
    framework_preference = Column(String(50), default="")     # Preferred script framework

    # Media production
    tts_voice = Column(String(100), default="")
    tts_engine = Column(String(50), default="")
    subtitle_style = Column(String(50), default="modern_bold")
    avatar_id = Column(Integer, nullable=True)            # AvatarProfile FK
    compose_template = Column(String(50), default="pip")  # pip / fullscreen / split

    # Publishing
    auto_publish = Column(Boolean, default=False)
    publish_account_ids = Column(Text, default="[]")      # JSON array of account IDs
    publish_time_slots = Column(Text, default='["12:00","18:00","20:00"]')  # JSON

    # Quality control
    review_mode = Column(String(20), default="manual")    # manual / semi_auto / full_auto
    quality_threshold = Column(Float, default=0.7)        # Min quality score to auto-pass

    # Schedule
    is_active = Column(Boolean, default=True)
    schedule_cron = Column(String(100), default="")       # Cron expression, e.g. "0 8 * * *"
    schedule_days = Column(Text, default='["mon","tue","wed","thu","fri"]')
    last_run_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class PipelineRun(Base):
    """Record of a single pipeline execution."""
    __tablename__ = "pipeline_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    config_id = Column(
        Integer,
        ForeignKey("pipeline_configs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Execution status
    status = Column(String(30), default="pending", nullable=False, index=True)
    # pending / topic_selection / script_generation / tts_generation /
    # video_composition / review_queue / publishing / completed / failed

    current_step = Column(String(50), default="")        # Human-readable current step
    progress = Column(Float, default=0.0)                # 0..100
    total_steps = Column(Integer, default=0)
    completed_steps = Column(Integer, default=0)

    # Outputs tracking (JSON arrays of IDs)
    topic_ids = Column(Text, default="[]")               # Selected topics
    script_ids = Column(Text, default="[]")              # Generated script IDs (creation_record IDs)
    media_task_ids = Column(Text, default="[]")          # Media tasks
    publish_task_ids = Column(Text, default="[]")        # Publish tasks
    approved_count = Column(Integer, default=0)
    rejected_count = Column(Integer, default=0)

    # Error tracking
    error_message = Column(Text, default="")
    error_step = Column(String(50), default="")

    # Timing
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class ContentPerformance(Base):
    """Track performance of published content for A/B analysis and strategy iteration."""
    __tablename__ = "content_performance"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Link to published content
    publish_task_id = Column(
        Integer,
        ForeignKey("publish_tasks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    creation_record_id = Column(
        Integer,
        ForeignKey("creation_records.id", ondelete="SET NULL"),
        nullable=True,
    )
    pipeline_run_id = Column(
        Integer,
        ForeignKey("pipeline_runs.id", ondelete="SET NULL"),
        nullable=True,
    )

    platform = Column(String(30), default="", index=True)
    platform_video_id = Column(String(200), default="")

    # Content metadata (for correlation)
    creation_mode = Column(String(30), default="")       # rewrite / template / original / auto_learn
    framework = Column(String(50), default="")           # Script framework used
    topic_keyword = Column(String(200), default="")      # Topic keyword
    script_variant = Column(Integer, default=0)          # Which variant (0-based)

    # Performance metrics (snapshots collected periodically)
    views = Column(Integer, default=0)
    likes = Column(Integer, default=0)
    comments = Column(Integer, default=0)
    shares = Column(Integer, default=0)
    saves = Column(Integer, default=0)
    watch_time_avg = Column(Float, default=0.0)          # Average watch time (seconds)
    completion_rate = Column(Float, default=0.0)          # % watched to end
    engagement_rate = Column(Float, default=0.0)          # (likes+comments+shares) / views

    # Conversion metrics
    profile_visits = Column(Integer, default=0)
    follows_gained = Column(Integer, default=0)
    link_clicks = Column(Integer, default=0)

    # Scoring
    performance_score = Column(Float, default=0.0)       # Composite score
    is_viral = Column(Boolean, default=False)            # Hit viral threshold

    # Timing
    collected_at = Column(DateTime, default=datetime.utcnow)
    published_at = Column(DateTime, nullable=True)
    hours_since_publish = Column(Integer, default=0)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
