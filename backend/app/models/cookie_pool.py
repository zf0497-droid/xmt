"""Cookie Pool model — manage multiple Douyin cookies for rotation."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, Float

from app.database import Base


class CookieEntry(Base):
    """A single Douyin cookie with health tracking."""
    __tablename__ = "cookie_pool"

    id = Column(Integer, primary_key=True, autoincrement=True)
    label = Column(String(100), default="")          # User-friendly label ("主账号", "备用1")
    cookie = Column(Text, default="")                # Full cookie header string
    phone = Column(String(20), default="")           # Bound phone number for auto-fill on re-login
    account_name = Column(String(100), default="")   # Douyin nickname (auto-extracted after login)
    is_active = Column(Boolean, default=True)        # Available for use

    # Health tracking
    search_ok = Column(Boolean, default=True)        # Can perform search?
    monitor_ok = Column(Boolean, default=True)       # Can monitor authors?
    last_search_test = Column(DateTime, nullable=True)
    last_used_at = Column(DateTime, nullable=True)
    fail_count = Column(Integer, default=0)          # Consecutive failures
    success_count = Column(Integer, default=0)       # Lifetime successes

    # Priority (lower = preferred)
    priority = Column(Integer, default=0)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
