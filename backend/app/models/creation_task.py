"""创作任务模型 — 记录每次文案创作的输入输出。"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, Float, DateTime, ForeignKey

from app.database import Base


class CreationTask(Base):
    """创作任务：记录一次文案生成的完整上下文和结果。"""
    __tablename__ = "creation_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_type = Column(String(30), default="original", index=True)  # original / recreate
    status = Column(String(30), default="pending", index=True)      # pending / generating / completed / failed

    # 模板/对话关联
    template_id = Column(Integer, ForeignKey("prompt_templates.id", ondelete="SET NULL"), nullable=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id", ondelete="SET NULL"), nullable=True)
    word_count = Column(Integer, default=0)               # 本次生成的字数设置

    # 输入参数
    model_slot = Column(String(30), default="default")   # default / fast / standard / advanced
    module_ids = Column(Text, default="[]")              # JSON: 使用的模块ID列表
    prompt_snapshot = Column(Text, default="{}")         # JSON: 实际拼装的完整prompt快照
    topic = Column(String(500), default="")              # 原创主题
    custom_instruction = Column(Text, default="")        # 用户自定义指令
    version_count = Column(Integer, default=1)           # 生成版本数

    # 二创专用字段
    source_text = Column(Text, default="")               # 原文内容
    source_url = Column(String(1000), default="")        # 来源链接
    source_platform = Column(String(50), default="")     # 来源平台

    # 输出结果
    result_versions = Column(Text, default="[]")         # JSON: 各版本生成结果
    total_tokens = Column(Integer, default=0)            # 总token数
    duration_ms = Column(Integer, default=0)             # 耗时（毫秒）
    error_message = Column(Text, default="")             # 错误信息

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
