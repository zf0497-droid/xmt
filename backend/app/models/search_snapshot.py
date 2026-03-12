"""Search snapshot model — one record per search execution."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Index
from app.database import Base


class SearchSnapshot(Base):
    __tablename__ = "search_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    keyword_id = Column(Integer, ForeignKey("search_keywords.id", ondelete="SET NULL"), nullable=True, index=True)
    keyword_text = Column(String(200), nullable=False, index=True)
    search_type = Column(String(20), default="general")
    total_results = Column(Integer, default=0)
    unique_authors = Column(Integer, default=0)
    new_authors = Column(Integer, default=0)
    searched_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_snapshot_keyword_time", "keyword_text", "searched_at"),
    )
