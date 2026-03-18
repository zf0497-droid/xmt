"""Follower snapshot model for tracking daily follower count."""

from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Index
from sqlalchemy.sql import func
from app.database import Base


class FollowerSnapshot(Base):
    """Daily follower count snapshot."""
    __tablename__ = "follower_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    author_id = Column(Integer, ForeignKey("authors.id", ondelete="CASCADE"), nullable=False)
    follower_count = Column(Integer, default=0)
    snapshot_date = Column(DateTime, nullable=False, index=True)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_author_snapshot_date", "author_id", "snapshot_date"),
    )
