"""SyncTask model - doubles as the task queue (PostgreSQL SKIP LOCKED).

Priority rules:
  - 10: manual (user click refresh/view detail) — highest
  - 50: scheduler (periodic monitoring tasks)
  - 100: pipeline/backfill (batch tasks) — lowest

Stage rules (for pipeline orchestration):
  - 1: author basic data
  - 2: video list
  - 3: video engagement metrics
  - 4: comment content
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime
from app.database import Base


class SyncTask(Base):
    __tablename__ = "sync_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_type = Column(String(50), nullable=False, index=True)
    # author_info / video_list / video_detail / comments

    source_type = Column(String(30), default="", index=True)
    # monitored / discovered / unmonitored

    target_id = Column(Integer, nullable=False, index=True)
    # author_id or video_id

    target_name = Column(String(255), default="")
    # display name

    status = Column(String(20), default="pending", index=True)
    # pending / running / done / failed

    error_msg = Column(Text, default="")

    triggered_by = Column(String(20), default="manual")
    # manual / scheduler / pipeline / backfill

    # ── Queue columns (Phase 2: PostgreSQL task queue) ──
    priority = Column(Integer, default=100, index=True)
    # 10=manual, 50=scheduler, 100=pipeline/backfill

    stage = Column(Integer, default=0, index=True)
    # 0=standalone, 1=author_data, 2=video_list, 3=video_detail, 4=comments

    worker_id = Column(String(50), nullable=True)
    # which worker claimed this task

    locked_at = Column(DateTime, nullable=True)
    # when the worker locked this task

    pipeline_id = Column(String(50), nullable=True, index=True)
    # group tasks by pipeline run

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
