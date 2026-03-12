"""Company profile model — stores enterprise context for AI content creation."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime

from app.database import Base


class CompanyProfile(Base):
    __tablename__ = "company_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Basic info
    name = Column(String(200), default="")              # 企业名称
    industry = Column(String(100), default="")           # 行业
    products = Column(Text, default="")                  # 核心产品/服务描述

    # Target audience
    target_audience = Column(Text, default="")           # 目标客户画像（年龄/性别/痛点/需求场景）

    # Brand identity
    brand_tone = Column(Text, default="")                # 品牌调性关键词（JSON array of strings）
    forbidden_words = Column(Text, default="")           # 禁忌词黑名单（JSON array of strings）

    # Differentiation
    selling_points = Column(Text, default="")            # 差异化卖点/核心优势

    # Example content (few-shot)
    example_copies = Column(Text, default="")            # 成功文案案例（JSON array of strings, 3-5条）

    # Competitor info
    competitors = Column(Text, default="")               # 竞品信息

    # Active flag (singleton pattern — only one active at a time)
    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
