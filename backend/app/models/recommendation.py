"""Recommendation model — stores scored content recommendations for user review.

Each recommendation links a video to a DemandProfile with pre-computed scoring,
decision context (reason, similar performance, uniqueness, usage hints),
and tracks user review status.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey

from app.database import Base


class Recommendation(Base):
    __tablename__ = "recommendations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(Integer, ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True)
    demand_profile_id = Column(Integer, ForeignKey("demand_profiles.id", ondelete="CASCADE"), nullable=False, index=True)

    # ── Scoring ──
    composite_score = Column(Float, default=0.0)  # Normalized 0-100
    confidence = Column(String(10), default="low")  # "high" | "medium" | "low"

    # ── Sub-scores (all normalized 0-100) — legacy, kept for backward compat ──
    score_viral = Column(Float, default=0.0)
    score_conversion = Column(Float, default=0.0)
    score_content_match = Column(Float, default=0.0)
    score_author_quality = Column(Float, default=0.0)
    score_freshness = Column(Float, default=0.0)

    # ── New evaluation system ──
    content_type = Column(String(20), default="")           # marketing/ip_building/traffic
    content_score = Column(Float, default=0.0)              # LLM quality score 0-10
    effect_metric = Column(Float, default=0.0)              # Type-specific effect metric value
    effect_metric_name = Column(String(30), default="")     # 获客效率/粉丝粘性/传播效率
    is_quality_work = Column(Boolean, default=False)
    quality_reason = Column(Text, default="")               # LLM evaluation rationale

    # ── Decision context ──
    reason = Column(Text, default="")
    similar_performance = Column(Text, default='{}')  # JSON: { same_author_avg, same_framework_avg }
    uniqueness_vs_assets = Column(Text, default='{}')  # JSON: { new_elements, existing_overlap_count }
    usage_hints = Column(Text, default='[]')  # JSON array of matched usage hints

    # ── Processing depth ──
    tier_level = Column(Integer, default=0)  # 0, 1, or 3

    # ── Source ──
    source = Column(String(20), default="quality", index=True)  # quality|new_work

    # ── Review status ──
    status = Column(String(20), default="pending", index=True)  # pending|approved|dismissed|irrelevant|created
    reviewed_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
