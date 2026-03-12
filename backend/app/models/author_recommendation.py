"""Author recommendation model — stores demand-match author recommendations for user review.

Each recommendation links a DiscoveredAuthor to a DemandProfile with pre-computed
7-dimension scoring, match reason, and tracks user review status.

Mirrors the Recommendation model pattern but for authors instead of videos.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, ForeignKey, Index, Boolean

from app.database import Base


class AuthorRecommendation(Base):
    __tablename__ = "author_recommendations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    discovered_author_id = Column(
        Integer,
        ForeignKey("discovered_authors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    demand_profile_id = Column(
        Integer,
        ForeignKey("demand_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # ── Author snapshot (denormalized for quick display) ──
    sec_uid = Column(String(255), nullable=False)
    nickname = Column(String(255), default="")
    avatar_url = Column(Text, default="")
    follower_count = Column(Integer, default=0)

    # ── Scoring ──
    demand_match_score = Column(Float, default=0.0)  # Composite 0-100
    content_alignment_score = Column(Float, default=0.0)
    conversion_power_score = Column(Float, default=0.0)
    viral_reproduction_score = Column(Float, default=0.0)
    low_fan_viral_score = Column(Float, default=0.0)
    engagement_quality_score = Column(Float, default=0.0)
    update_activity_score = Column(Float, default=0.0)
    negative_filter_score = Column(Float, default=0.0)

    # ── Match context ──
    demand_match_label = Column(String(20), default="")  # strong_match | potential
    reason = Column(Text, default="")                     # Auto-generated match reason
    analyzed_video_count = Column(Integer, default=0)
    analysis_mode = Column(String(10), default="quick")   # quick | deep

    # ── Review status ──
    status = Column(String(20), default="pending", index=True)  # pending | approved | dismissed | monitoring
    reviewed_at = Column(DateTime, nullable=True)

    # ── Trigger info ──
    trigger_source = Column(String(50), default="")       # search/keyword_name | scheduler | manual
    is_new = Column(Boolean, default=True)                 # True if never shown to user before

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("ix_author_rec_status_score", "status", "demand_match_score"),
        # Prevent duplicate pending recommendations for the same author+profile
        Index("ix_author_rec_unique", "discovered_author_id", "demand_profile_id", unique=True),
    )
