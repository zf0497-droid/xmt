"""Search result model — individual video/author items within a snapshot."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Index
from app.database import Base


class SearchResult(Base):
    __tablename__ = "search_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    snapshot_id = Column(Integer, ForeignKey("search_snapshots.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, default=0)  # rank in search results
    aweme_id = Column(String(64), default="")
    author_sec_uid = Column(String(255), nullable=False, index=True)
    author_nickname = Column(String(255), default="")
    author_avatar_url = Column(Text, default="")
    author_follower_count = Column(Integer, default=0)
    video_desc = Column(Text, default="")
    digg_count = Column(Integer, default=0)
    comment_count = Column(Integer, default=0)
    share_count = Column(Integer, default=0)
    collect_count = Column(Integer, default=0)
    publish_time = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("ix_result_snapshot_author", "snapshot_id", "author_sec_uid"),
    )
