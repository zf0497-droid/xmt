"""Author discovery configuration model.

Stores user-configurable weights for the 7-dimension demand-driven
author scoring system. Supports a global default (demand_profile_id=NULL)
and per-DemandProfile overrides.

Dimensions:
  1. content_alignment  — 内容契合度
  2. conversion_power   — 获客转化力
  3. viral_reproduction — 爆款复现力
  4. low_fan_viral      — 低粉爆款力
  5. engagement_quality — 互动质量
  6. update_activity    — 更新活跃度
  7. negative_filter    — 负向过滤
"""

from datetime import datetime
from sqlalchemy import Column, Integer, Float, String, Boolean, DateTime, ForeignKey
from app.database import Base


class AuthorDiscoveryConfig(Base):
    __tablename__ = "author_discovery_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # NULL = global default; non-NULL = per-DemandProfile override
    demand_profile_id = Column(
        Integer,
        ForeignKey("demand_profiles.id", ondelete="CASCADE"),
        nullable=True,
        unique=True,
    )

    name = Column(String(50), default="default")  # preset name: default / conversion / content / balanced

    # ── 7-dimension weights (should sum to 1.0) ──
    w_content_alignment = Column(Float, default=0.25)    # 内容契合度
    w_conversion_power = Column(Float, default=0.20)     # 获客转化力
    w_viral_reproduction = Column(Float, default=0.15)   # 爆款复现力
    w_low_fan_viral = Column(Float, default=0.15)        # 低粉爆款力
    w_engagement_quality = Column(Float, default=0.10)   # 互动质量
    w_update_activity = Column(Float, default=0.10)      # 更新活跃度
    w_negative_filter = Column(Float, default=0.05)      # 负向过滤

    # ── Low-fan viral threshold ──
    low_fan_ceiling = Column(Integer, default=10000)      # 低粉爆款力适用的粉丝上限
    low_fan_ultra_low = Column(Integer, default=500)      # 极低粉阈值
    low_fan_low = Column(Integer, default=1000)           # 低粉阈值
    low_fan_small = Column(Integer, default=5000)         # 小号阈值

    # ── Label thresholds ──
    threshold_strong_match = Column(Float, default=75.0)  # >= strong_match => 强匹配
    threshold_potential = Column(Float, default=55.0)     # >= potential => 潜力
    threshold_normal = Column(Float, default=35.0)        # >= normal => 一般; below => 不匹配

    # ── Auto deep-analysis ──
    auto_deep_analysis = Column(Boolean, default=True)
    auto_deep_threshold = Column(Float, default=50.0)     # basic score above this triggers deep analysis
    max_deep_per_cycle = Column(Integer, default=10)      # max authors to deep-analyze per scheduler cycle

    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
