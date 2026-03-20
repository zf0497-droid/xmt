"""对话模型 — 对话会话 + 对话消息。"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey

from app.database import Base


class ChatSession(Base):
    """对话会话：一次完整的对话上下文。"""
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, ForeignKey("creation_tasks.id", ondelete="SET NULL"), nullable=True)
    template_id = Column(Integer, ForeignKey("prompt_templates.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(200), default="")
    status = Column(String(30), default="active", index=True)  # active / archived
    model_slot = Column(String(30), default="default")
    context_turns = Column(Integer, default=4)  # 上下文轮数，0=全部

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ChatMessage(Base):
    """对话消息：单条消息记录。"""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)    # user / assistant / system
    content = Column(Text, default="")
    attachments = Column(Text, default="[]")     # JSON
    token_count = Column(Integer, default=0)
    msg_metadata = Column("metadata", Text, default="{}")  # JSON: type, generate_group_id, version_index, etc.

    created_at = Column(DateTime, default=datetime.utcnow)
