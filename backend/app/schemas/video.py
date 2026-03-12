"""Video schemas."""

from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class VideoResponse(BaseModel):
    id: int
    aweme_id: str
    author_id: int
    desc: str
    cover_url: str
    video_url: str
    duration: int
    digg_count: int
    comment_count: int
    share_count: int
    collect_count: int
    play_count: int
    viral_score: float
    viral_level: str
    transcript: str
    transcript_source: str
    is_downloaded: bool
    download_path: str
    publish_time: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    # Joined fields
    author_nickname: str = ""
    author_avatar: str = ""

    class Config:
        from_attributes = True


class MetricsHistoryResponse(BaseModel):
    id: int
    video_id: int
    digg_count: int
    comment_count: int
    share_count: int
    collect_count: int
    play_count: int
    viral_score: float
    recorded_at: datetime

    class Config:
        from_attributes = True


class TranscriptResponse(BaseModel):
    video_id: int
    transcript: str
    source: str  # subtitle / asr / desc
    desc: str
    formatted: str  # Full formatted output
