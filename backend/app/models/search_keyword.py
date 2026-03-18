"""Search keyword model for scheduled keyword monitoring."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Float, Text
from app.database import Base


class SearchKeyword(Base):
    __tablename__ = "search_keywords"

    id = Column(Integer, primary_key=True, autoincrement=True)
    keyword = Column(String(200), nullable=False, index=True)
    search_type = Column(String(20), default="general")  # general | video | user
    is_active = Column(Boolean, default=True)
    schedule_minutes = Column(Integer, default=720)  # search interval in minutes, min 5
    last_searched_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # === Last execution result ===
    last_search_success = Column(Boolean, nullable=True)
    last_search_video_count = Column(Integer, default=0)
    last_search_author_count = Column(Integer, default=0)

    # === Search time range filter ===
    search_publish_days = Column(Integer, default=0)  # 0=不限,1,2,3,7,15,30,60,90,150

    # === Keyword source & tracking (Phase 6) ===
    keyword_source = Column(String(20), default="manual")  # manual / llm_generated / evolved
    keyword_category = Column(String(20), default="core")  # core / longtail / competitive
    discovered_author_count = Column(Integer, default=0)     # Total authors discovered via this keyword
    high_match_author_count = Column(Integer, default=0)     # Authors with strong_match label
    effectiveness_score = Column(Float, default=0.0)         # Computed effectiveness (0-100)
    parent_keyword_id = Column(Integer, nullable=True)       # For evolved keywords, links to parent
