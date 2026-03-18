"""Author model."""

from datetime import datetime
from sqlalchemy import Column, Integer, Float, String, Boolean, DateTime, Text
from app.database import Base


class Author(Base):
    __tablename__ = "authors"

    id = Column(Integer, primary_key=True, autoincrement=True)
    sec_uid = Column(String(255), unique=True, nullable=False, index=True)
    nickname = Column(String(255), default="")
    avatar_url = Column(Text, default="")
    signature = Column(Text, default="")
    unique_id = Column(String(255), default="")  # douyin ID
    follower_count = Column(Integer, default=0)
    following_count = Column(Integer, default=0)
    aweme_count = Column(Integer, default=0)
    total_favorited = Column(Integer, default=0)
    ip_location = Column(String(100), default="")
    enterprise_verify_reason = Column(String(255), default="")
    tags = Column(String(500), default="")
    industry = Column(String(100), default="", index=True)
    group_name = Column(String(100), default="default")
    is_monitoring = Column(Boolean, default=False)
    check_interval_minutes = Column(Integer, default=60)
    last_check_at = Column(DateTime, nullable=True)
    newest_video_at = Column(DateTime, nullable=True)
    consecutive_fail_count = Column(Integer, default=0)
    last_retry_at = Column(DateTime, nullable=True)

    # Baseline metrics
    baseline_play_rate = Column(Float, nullable=True)
    baseline_engagement_rate = Column(Float, nullable=True)
    baseline_digg_velocity = Column(Float, nullable=True)
    baseline_updated_at = Column(DateTime, nullable=True)

    # Quality assessment
    quality_score = Column(Float, nullable=True)
    quality_detail = Column(Text, nullable=True)
    quality_updated_at = Column(DateTime, nullable=True)

    # Intention data cache
    avg_intention_count = Column(Float, default=0.0)
    intention_work_rate = Column(Float, default=0.0)
    intention_cache_updated_at = Column(DateTime, nullable=True)

    # Search discovery tracking
    search_discovered = Column(Boolean, default=False, index=True)
    first_seen_at = Column(DateTime, nullable=True)
    last_seen_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
