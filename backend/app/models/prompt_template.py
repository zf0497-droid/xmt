"""提示词模板模型 — 模板 + 模板私有模块。"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey

from app.database import Base


class PromptTemplate(Base):
    """提示词模板：预定义的创作流程模板。"""
    __tablename__ = "prompt_templates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    slug = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(String(500), default="")
    icon = Column(String(50), default="FileText")       # lucide图标名
    is_builtin = Column(Boolean, default=False)          # 预置模板不可删除
    is_active = Column(Boolean, default=True)
    sort_order = Column(Integer, default=0)
    default_word_count = Column(Integer, default=0)      # 默认字数限制（0=不限）
    default_version_count = Column(Integer, default=1)   # 默认生成数量
    requires_source = Column(Boolean, default=False)     # 是否需要原文（二创类模板=True）

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class TemplateModule(Base):
    """模板私有模块：属于某个模板的提示词模块。"""
    __tablename__ = "template_modules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    template_id = Column(Integer, ForeignKey("prompt_templates.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    description = Column(String(500), default="")
    prompt_text = Column(Text, nullable=False)
    is_required = Column(Boolean, default=False)         # 企业画像模块=true
    sort_order = Column(Integer, default=0)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
