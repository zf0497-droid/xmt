"""文案库模型 — 文案分类 + 文案条目。"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey

from app.database import Base


class ContentCategory(Base):
    """文案分类：爆款开头、优质结尾、信任话术等。"""
    __tablename__ = "content_categories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    sort_order = Column(Integer, default=0)
    is_builtin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ContentItem(Base):
    """文案条目：可被提示词模块引用的文案片段。"""
    __tablename__ = "content_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(200), nullable=True, default="")
    content = Column(Text, nullable=False)
    category_id = Column(Integer, ForeignKey("content_categories.id", ondelete="CASCADE"), nullable=False, index=True)
    tags = Column(Text, default="[]")  # JSON array
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
