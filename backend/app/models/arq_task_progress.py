"""ARQ task progress tracking model."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text
from app.database import Base


class ArqTaskProgress(Base):
    __tablename__ = "arq_task_progress"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(String(255), unique=True, nullable=False, index=True)
    task_type = Column(String(50), nullable=False, index=True)  # refresh_author/refresh_video/fetch_comments
    target_id = Column(String(255), nullable=False)  # sec_uid or aweme_id
    target_name = Column(String(500), default="")  # nickname or video desc
    status = Column(String(20), default="pending", index=True)  # pending/running/completed/failed
    progress = Column(Float, default=0.0)  # 0-100
    retry_count = Column(Integer, default=0)
    error_message = Column(Text, default="")
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
