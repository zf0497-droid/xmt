"""Content analysis model for LLM-powered video and author analysis."""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey

from app.database import Base


class ContentAnalysis(Base):
    __tablename__ = "content_analyses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    video_id = Column(Integer, ForeignKey("videos.id"), unique=True, nullable=False, index=True)

    # Structured analysis results (JSON strings)
    hook_analysis = Column(Text, default="")
    structure_analysis = Column(Text, default="")
    emotion_flow = Column(Text, default="")
    key_topics = Column(Text, default="")
    cta_analysis = Column(Text, default="")
    writing_style = Column(Text, default="")
    viral_factors = Column(Text, default="")
    reusable_patterns = Column(Text, default="")
    full_analysis = Column(Text, default="")

    # Framework analysis (Phase 1.2)
    framework_type = Column(String(30), default="")  # 3t/pain_solution/fab/inverted_pyramid/story_arc/hook_loop/aida/suspense_reversal
    framework_analysis = Column(Text, default="")  # JSON: detailed framework breakdown with sections, time_range, techniques

    model_used = Column(String(100), default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
