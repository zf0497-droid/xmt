"""提示词模块模型 — 文案创作系统的可组合提示词模块。"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime

from app.database import Base


class PromptModule(Base):
    """提示词模块：可组合的提示词积木块。"""
    __tablename__ = "prompt_modules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)          # 模块名称，如"角色设定"
    slug = Column(String(50), unique=True, nullable=False, index=True)  # 唯一标识，如"role_setup"
    category = Column(String(50), default="system")     # system / user / custom
    description = Column(String(500), default="")       # 模块说明
    prompt_text = Column(Text, nullable=False)           # 提示词正文
    is_builtin = Column(Boolean, default=False)          # 内置模块不可删除
    is_active = Column(Boolean, default=True)            # 启用/禁用
    sort_order = Column(Integer, default=0)              # 排序序号

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
