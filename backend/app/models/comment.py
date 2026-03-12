"""Comment model for storing video comment data from Douyin."""

from datetime import datetime
from sqlalchemy import Column, Integer, Float, String, DateTime, Text, ForeignKey, Index
from app.database import Base


class Comment(Base):
    __tablename__ = "comments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(Integer, ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True)
    aweme_id = Column(String(64), nullable=False, index=True)
    comment_id = Column(String(64), unique=True, nullable=False, index=True)
    parent_comment_id = Column(String(64), nullable=True, index=True)

    # Content
    text = Column(Text, default="")

    # User info
    user_nickname = Column(String(200), default="")
    user_sec_uid = Column(String(200), default="")

    # Metrics
    digg_count = Column(Integer, default=0)
    reply_count = Column(Integer, default=0)

    # Metadata
    create_time = Column(DateTime, nullable=True)

    # System
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_comments_video_parent", "video_id", "parent_comment_id"),
    )
