"""Video model."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey
from app.database import Base


class Video(Base):
    __tablename__ = "videos"

    id = Column(Integer, primary_key=True, autoincrement=True)
    aweme_id = Column(String(64), unique=True, nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("authors.id", ondelete="CASCADE"), nullable=False, index=True)

    # Content
    desc = Column(Text, default="")
    cover_url = Column(Text, default="")
    video_url = Column(Text, default="")
    duration = Column(Integer, default=0)

    # Engagement metrics
    digg_count = Column(Integer, default=0)
    comment_count = Column(Integer, default=0)
    share_count = Column(Integer, default=0)
    collect_count = Column(Integer, default=0)
    play_count = Column(Integer, default=0)

    # Transcript / subtitle
    transcript = Column(Text, default="")
    transcript_source = Column(String(20), default="")
    subtitle_url = Column(Text, default="")

    # Download
    is_downloaded = Column(Boolean, default=False)
    download_path = Column(String(500), default="")

    # Independent monitoring
    independent_monitor = Column(Boolean, default=False)
    monitor_interval_minutes = Column(Integer, default=0)
    last_monitored_at = Column(DateTime, nullable=True)

    # Comments
    comments_fetched_at = Column(DateTime, nullable=True)
    consecutive_fail_count = Column(Integer, default=0)
    last_retry_at = Column(DateTime, nullable=True)

    # Content analysis
    content_category = Column(String(100), default="")
    has_cta = Column(Boolean, default=False)
    cta_type = Column(String(50), default="")
    estimated_roi_tier = Column(String(20), default="")
    is_paid_traffic = Column(Boolean, default=False)

    # Quality evaluation
    content_type_label = Column(String(50), default="")
    content_score = Column(Float, default=0.0)
    effect_metric = Column(Float, default=0.0)
    effect_metric_name = Column(String(50), default="")
    is_quality_work = Column(Boolean, default=False)
    quality_reason = Column(Text, default="")
    evaluation_status = Column(String(20), default="")
    quality_evaluated_at = Column(DateTime, nullable=True)

    # Viral analysis
    viral_score = Column(Float, default=0.0)
    viral_level = Column(String(20), default="normal")
    anomaly_flag = Column(String(20), default="none")
    score_detail = Column(Text, nullable=True)  # Changed from score_breakdown to match entity_ssot_service
    score_updated_at = Column(DateTime, nullable=True)

    # Timestamps
    publish_time = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
