"""Author schemas."""

from pydantic import BaseModel, field_validator
from typing import Optional
from datetime import datetime


class AuthorCreate(BaseModel):
    url: str  # Douyin profile URL or sec_uid
    group_name: str = "default"
    check_interval_minutes: int = 60


class AuthorUpdate(BaseModel):
    is_monitoring: Optional[bool] = None
    check_interval_minutes: Optional[int] = None
    group_name: Optional[str] = None
    tags: Optional[str] = None
    industry: Optional[str] = None


class AuthorResponse(BaseModel):
    id: int
    sec_uid: str
    nickname: str
    avatar_url: str
    signature: str
    unique_id: str
    follower_count: int
    following_count: int
    aweme_count: int
    total_favorited: int
    tags: str
    industry: str
    group_name: str
    is_monitoring: bool
    check_interval_minutes: int
    last_check_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    # Quality score
    quality_score: Optional[float] = None
    quality_detail: Optional[str] = ""
    quality_updated_at: Optional[datetime] = None
    # Intention cache
    avg_intention_count: float = 0.0
    intention_work_rate: float = 0.0
    # Computed fields
    viral_video_count: int = 0
    total_video_count: int = 0
    yesterday_growth: int = 0
    growth_trend: float = 0.0
    groups: list[str] = []
    publish_frequency: Optional[float] = None   # 月更条数（基于最近3条视频间隔）
    first_publish_at: Optional[datetime] = None  # 最早视频发布时间（起号时间）

    @field_validator('quality_detail', mode='before')
    @classmethod
    def handle_none_quality_detail(cls, v):
        return v if v is not None else ""

    class Config:
        from_attributes = True
