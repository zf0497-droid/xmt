"""Discovered author model — aggregated benchmark scoring across searches."""

from datetime import datetime
from sqlalchemy import Column, Integer, Float, String, Boolean, DateTime, Text, Index, JSON
from app.database import Base


class DiscoveredAuthor(Base):
    __tablename__ = "discovered_authors"

    id = Column(Integer, primary_key=True, autoincrement=True)
    sec_uid = Column(String(255), unique=True, nullable=False, index=True)
    nickname = Column(String(255), default="")
    avatar_url = Column(Text, default="")
    follower_count = Column(Integer, default=0)
    following_count = Column(Integer, default=0)
    signature = Column(Text, default="")
    unique_id = Column(String(255), default="")
    industry = Column(String(100), default="", index=True)

    # === 7-dimension scores (0-100) — original (legacy, kept for data) ===
    frequency_score = Column(Float, default=0.0)
    newface_score = Column(Float, default=0.0)
    cross_keyword_score = Column(Float, default=0.0)
    potential_score = Column(Float, default=0.0)
    trend_score = Column(Float, default=0.0)
    freshness_score = Column(Float, default=0.0)
    consistency_score = Column(Float, default=0.0)

    # === 6 deep-profile dimensions (legacy, kept for data) ===
    like_follower_ratio = Column(Float, default=0.0)
    viral_hit_rate = Column(Float, default=0.0)
    update_frequency = Column(Float, default=0.0)
    monetization_type = Column(String(30), default="")
    content_matrix = Column(Text, default="")
    growth_trend = Column(Float, default=0.0)

    # === Deep profile scores (0-100, legacy) ===
    like_ratio_score = Column(Float, default=0.0)
    viral_rate_score = Column(Float, default=0.0)
    activity_score = Column(Float, default=0.0)
    growth_score = Column(Float, default=0.0)
    monetization_score = Column(Float, default=0.0)
    matrix_score = Column(Float, default=0.0)

    total_score = Column(Float, default=0.0, index=True)

    # === Stats ===
    total_appearances = Column(Integer, default=0)
    keyword_count = Column(Integer, default=0)
    total_favorited = Column(Integer, default=0)
    aweme_count = Column(Integer, default=0)
    first_seen_at = Column(DateTime, default=datetime.utcnow)
    last_seen_at = Column(DateTime, default=datetime.utcnow)
    is_monitored = Column(Boolean, default=False)
    label = Column(String(20), default="normal", index=True)  # legacy: benchmark | potential | normal

    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # === Demand-driven match scoring (7 dimensions, 0-100) ===
    demand_match_score = Column(Float, default=0.0, index=True)
    content_alignment_score = Column(Float, default=0.0)
    conversion_power_score = Column(Float, default=0.0)
    viral_reproduction_score = Column(Float, default=0.0)
    low_fan_viral_score = Column(Float, default=0.0)
    engagement_quality_score = Column(Float, default=0.0)
    update_activity_score = Column(Float, default=0.0)
    negative_filter_score = Column(Float, default=0.0)

    demand_match_label = Column(String(20), default="")
    demand_match_reason = Column(Text, default="")
    demand_profile_id = Column(Integer, nullable=True)
    analyzed_video_count = Column(Integer, default=0)
    deep_analyzed_at = Column(DateTime, nullable=True)

    # === Intent comment analysis ===
    intent_comment_ratio = Column(Float, default=0.0)
    conversion_power_index = Column(Float, default=0.0)
    intent_comment_summary = Column(Text, default="")

    # === Two-level filter result ===
    filter_result = Column(String(20), default="")

    # === Three-dimensional content type classification ===
    content_type_labels = Column(Text, default="")         # JSON: {"marketing": 0.7, "ip_building": 0.3}
    content_type_primary = Column(String(20), default="", index=True)  # marketing / ip_building / traffic
    content_type_manual = Column(String(20), default="")   # User manual override, null = not overridden

    # === Marketing type metrics ===
    marketing_viral_ratio = Column(Float, default=0.0)     # High-conversion viral ratio in window
    marketing_intent_density = Column(Float, default=0.0)  # Intent comment density (inquiry+demand / total)
    marketing_cta_rate = Column(Float, default=0.0)        # CTA presence rate in videos
    marketing_score = Column(Float, default=0.0)           # Marketing composite score (0-100)

    # === IP building type metrics ===
    ip_positive_viral_ratio = Column(Float, default=0.0)   # Positive + high-engagement viral ratio
    ip_positive_density = Column(Float, default=0.0)       # Positive comment density
    ip_engagement_depth = Column(Float, default=0.0)       # Deep engagement ratio (collect+share / total)
    ip_score = Column(Float, default=0.0)                  # IP composite score (0-100)

    # === Traffic type metrics ===
    traffic_viral_ratio = Column(Float, default=0.0)       # High-engagement viral ratio
    traffic_rank_performance = Column(Float, default=0.0)  # Same-track top N% performance
    traffic_avg_engagement = Column(Float, default=0.0)    # Average engagement absolute value
    traffic_score = Column(Float, default=0.0)             # Traffic composite score (0-100)

    # === Activity analysis (replaces fixed 50-day threshold) ===
    publish_frequency_avg = Column(Float, default=0.0)     # Historical avg publish frequency (posts/week)
    publish_frequency_recent = Column(Float, default=0.0)  # Recent publish frequency
    activity_status = Column(String(20), default="")       # active / slowing / inactive

    # === Industry track (LLM-identified) ===
    industry_track = Column(String(50), default="")

    # === New evaluation system (quality work metrics) ===
    quality_work_count = Column(Integer, default=0)
    quality_work_ratio = Column(Float, default=0.0)
    avg_content_score = Column(Float, default=0.0)
    avg_effect_metric = Column(Float, default=0.0)
    quality_evaluated_at = Column(DateTime, nullable=True)

    # === Funnel selection state ===
    auto_selected = Column(Boolean, default=False)               # True if selected by automatic Top% funnel
    funnel_score = Column(Float, default=0.0)                    # Aggregated engagement score used for ranking
    funnel_selected_at = Column(DateTime, nullable=True)         # Last time this author was selected by funnel

    __table_args__ = (
        Index("ix_discovered_label_score", "label", "total_score"),
        Index("ix_discovered_demand_match", "demand_match_label", "demand_match_score"),
        Index("ix_discovered_content_type", "content_type_primary", "marketing_score"),
    )


class BenchmarkConfig(Base):
    """User-configurable weights for benchmark scoring dimensions."""
    __tablename__ = "benchmark_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), default="default")  # preset name: default/conversion/content/growth/balanced

    # Original 7-dimension weights
    weight_frequency = Column(Float, default=0.10)
    weight_newface = Column(Float, default=0.05)
    weight_cross_keyword = Column(Float, default=0.10)
    weight_potential = Column(Float, default=0.10)
    weight_trend = Column(Float, default=0.05)
    weight_freshness = Column(Float, default=0.05)
    weight_consistency = Column(Float, default=0.10)

    # New 6-dimension weights (Phase 1.3)
    weight_like_ratio = Column(Float, default=0.10)
    weight_viral_rate = Column(Float, default=0.15)
    weight_activity = Column(Float, default=0.05)
    weight_growth = Column(Float, default=0.05)
    weight_monetization = Column(Float, default=0.05)
    weight_matrix = Column(Float, default=0.05)

    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
