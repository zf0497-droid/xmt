"""DemandProfile model — user-defined demand templates that drive all scoring and recommendations.

Each DemandProfile defines what kind of content the enterprise currently needs,
configurable scoring weights, conversion signal keywords, and automation depth.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text

from app.database import Base


class DemandProfile(Base):
    __tablename__ = "demand_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False, default="")
    description = Column(Text, default="")
    is_active = Column(Boolean, default=False, index=True)
    source = Column(String(30), default="custom")  # "custom" | "marketplace"

    # ── Content goals ──
    goal_type = Column(String(50), default="")  # e.g. "投流获客"/"流量激活"/"品牌种草"/"知识IP"
    goal_keywords = Column(Text, default="[]")  # JSON array: ["全屋定制","装修避坑"]
    negative_keywords = Column(Text, default="[]")  # JSON array: ["抽奖","福利"]
    conversion_keywords = Column(Text, default='["多少钱","怎么买","链接","同款","在哪买","价格","工厂"]')  # JSON array

    # ── Scoring weights (sum should = 1.0, user-adjustable) ──
    w_viral_potential = Column(Float, default=0.25)
    w_conversion_signal = Column(Float, default=0.25)
    w_content_match = Column(Float, default=0.20)
    w_author_quality = Column(Float, default=0.15)
    w_freshness = Column(Float, default=0.15)

    # ── Preferences ──
    preferred_content_types = Column(Text, default='[]')  # JSON array: ["转化","教程","种草"]
    min_score_threshold = Column(Integer, default=50)
    cross_industry = Column(Boolean, default=True)

    # ── Review assistance (enriched decision context) ──
    competitor_author_ids = Column(Text, default='[]')  # JSON array of author IDs
    usage_hint_templates = Column(Text, default='[]')  # JSON array: ["适合投DOU+","可作为口播脚本参考"]

    # ── Automation depth ──
    auto_depth = Column(String(20), default="to_script")  # "to_script" | "to_video" | "to_publish"
    auto_analyze_viral = Column(Boolean, default=True)
    auto_analyze_threshold = Column(Integer, default=75)

    # ── Evaluation window & thresholds (legacy single-window) ──
    evaluation_window_days = Column(Integer, default=30)
    min_viral_ratio = Column(Float, default=0.2)

    # ── Custom quality evaluation instructions ──
    quality_eval_instructions = Column(Text, default="")

    # ── Three-dimensional content type configuration ──
    target_content_types = Column(Text, default='["marketing"]')  # JSON: ["marketing", "ip_building", "traffic"]

    # Per-type evaluation windows (days)
    marketing_window_days = Column(Integer, default=30)
    ip_window_days = Column(Integer, default=60)
    traffic_window_days = Column(Integer, default=14)

    # Per-type viral thresholds (ratio 0-1)
    marketing_viral_threshold = Column(Float, default=0.2)
    ip_viral_threshold = Column(Float, default=0.15)
    traffic_viral_threshold = Column(Float, default=0.1)

    # Per-type "同赛道前列" ranking thresholds (Top N%)
    marketing_top_n_percent = Column(Integer, default=10)  # 营销类: 互动评论率+评论转化率 Top N%
    ip_top_n_percent = Column(Integer, default=10)         # IP类: 互动量 Top N%
    traffic_top_n_percent = Column(Integer, default=10)    # 流量类: 互动量 Top N%

    # Maximum days since last publish to qualify as "active" (all types)
    max_inactive_days = Column(Integer, default=50)        # 断更不超过N天

    # ── New evaluation baselines ──
    content_quality_baseline = Column(Float, default=6.0)         # Content score threshold (0-10)
    marketing_intent_baseline = Column(Float, default=0.05)       # 获客效率 threshold
    ip_stickiness_baseline = Column(Float, default=0.1)           # 粉丝粘性 threshold
    traffic_engagement_baseline = Column(Float, default=5000.0)   # 传播效率 threshold (weighted engagement)

    # ── Top% pre-filter for LLM analysis ──
    analysis_top_percent = Column(Float, default=15.0)            # Analyze top N% by engagement
    min_analysis_count = Column(Integer, default=10)              # Floor: always analyze at least N
    max_analysis_count = Column(Integer, default=50)              # Cap: never analyze more than N

    # ── Funnel analysis window ──
    analysis_window_days = Column(Integer, default=30)            # Only analyse works published within this window

    # ── Self-learning drift tracking ──
    learning_drift = Column(Text, default='{}')

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
