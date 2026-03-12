"""Topic selection model – tracks the content pipeline from discovery to completion."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from app.database import Base


class TopicSelection(Base):
    __tablename__ = "topic_selections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(
        Integer,
        ForeignKey("videos.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )

    # Workflow status: saved -> selected -> in_progress -> completed
    status = Column(String(20), default="saved", nullable=False)

    # Who performed the last action (no auth system, manual entry)
    operator_name = Column(String(100), default="")

    # Notes: topic rationale, creative angle, etc.
    notes = Column(Text, default="")

    # Comma-separated tags for categorization, e.g. "美食,探店"
    tags = Column(String(500), default="")

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
