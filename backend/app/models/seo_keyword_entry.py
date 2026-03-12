"""SEO keyword entry model — persists collected keywords from searches.

Categories:
  - suggestion: autocomplete suggestion
  - hashtag: extracted topic hashtags from video descriptions (#tag)
  - description_keyword: high-frequency Chinese words from video descriptions
  - related: related keyword from search data
  - manual: user-created
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime

from app.database import Base


class SeoKeywordEntry(Base):
    __tablename__ = "seo_keyword_entries"

    id = Column(Integer, primary_key=True, autoincrement=True)

    keyword = Column(String(200), nullable=False, index=True)

    # Category: suggestion / hashtag / related / manual
    category = Column(String(30), default="suggestion")

    # Which search keyword triggered this entry
    source_search_keyword = Column(String(200), default="")

    # How many times this keyword appeared across searches
    frequency = Column(Integer, default=1)

    is_manual = Column(Boolean, default=False)

    created_at = Column(DateTime, default=datetime.utcnow)
