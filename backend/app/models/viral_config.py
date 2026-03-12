"""Viral scoring configuration model.

Supports global default config (author_id=NULL) and per-author overrides.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, Float, Boolean, DateTime, ForeignKey
from app.database import Base


class ViralConfig(Base):
    __tablename__ = "viral_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    author_id = Column(Integer, ForeignKey("authors.id", ondelete="CASCADE"), nullable=True, unique=True)
    # author_id=NULL -> global default config
    # author_id=N   -> per-author override

    # Dimension weights (should sum to 100)
    weight_engagement = Column(Float, default=35.0)
    weight_velocity = Column(Float, default=25.0)
    weight_relative = Column(Float, default=20.0)
    weight_freshness = Column(Float, default=20.0)

    # Viral level thresholds
    threshold_super_viral = Column(Float, default=90.0)
    threshold_viral = Column(Float, default=75.0)
    threshold_hot = Column(Float, default=55.0)
    threshold_rising = Column(Float, default=30.0)

    # Interaction weights (applied when computing weighted interaction total)
    interaction_weight_digg = Column(Float, default=5.0)       # 点赞权重
    interaction_weight_comment = Column(Float, default=10.0)   # 评论权重
    interaction_weight_share = Column(Float, default=2.5)      # 分享/转发权重
    interaction_weight_collect = Column(Float, default=2.5)    # 收藏权重

    # Anomaly detection
    anomaly_detection = Column(Boolean, default=True)
    anomaly_spike_ratio = Column(Float, default=5.0)   # spike multiplier
    anomaly_drop_ratio = Column(Float, default=0.3)     # drop threshold

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
