"""企业画像模型 — 动态字段系统，用户可自定义模块。"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean

from app.database import Base


class CompanyProfileField(Base):
    """企业画像字段：每行一个字段，用户可增删改排序。"""
    __tablename__ = "company_profile_fields"

    id = Column(Integer, primary_key=True, autoincrement=True)
    field_name = Column(String(200), nullable=False, default="")
    field_value = Column(Text, default="")
    sort_order = Column(Integer, default=0)
    is_builtin = Column(Boolean, default=False)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
