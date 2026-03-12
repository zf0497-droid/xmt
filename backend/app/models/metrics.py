"""Metrics history model for tracking video data changes over time."""

from datetime import datetime
from sqlalchemy import Column, Integer, Float, DateTime, ForeignKey
from app.database import Base


class MetricsHistory(Base):
    __tablename__ = "metrics_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(Integer, ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True)

    digg_count = Column(Integer, default=0)
    comment_count = Column(Integer, default=0)
    share_count = Column(Integer, default=0)
    collect_count = Column(Integer, default=0)
    play_count = Column(Integer, default=0)
    viral_score = Column(Float, default=0.0)

    recorded_at = Column(DateTime, default=datetime.utcnow)
