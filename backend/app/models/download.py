"""Download task model."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from app.database import Base


class DownloadTask(Base):
    __tablename__ = "download_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(Integer, ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True)

    status = Column(String(20), default="pending")  # pending/downloading/completed/failed
    progress = Column(Integer, default=0)  # 0-100
    file_path = Column(String(500), default="")
    file_size = Column(Integer, default=0)
    error_message = Column(Text, default="")

    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
