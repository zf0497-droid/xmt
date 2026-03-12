"""Notification model for the unified notification center."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text

from app.database import Base


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Type categorization
    # new_video | viral_promotion | anomaly_alert | transcript_done
    # download_done | topic_update | system_error | author_refresh
    type = Column(String(30), nullable=False, index=True)

    # Level: info | success | warning | error
    level = Column(String(10), default="info")

    title = Column(String(200), nullable=False)
    message = Column(Text, default="")

    # Optional references
    author_id = Column(Integer, nullable=True)
    video_id = Column(Integer, nullable=True)

    # For frontend navigation
    link_url = Column(String(500), default="")
    cover_url = Column(String(500), default="")

    # Read status
    is_read = Column(Boolean, default=False, index=True)

    created_at = Column(DateTime, default=datetime.utcnow)
