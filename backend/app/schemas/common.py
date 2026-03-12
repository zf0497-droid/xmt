"""Common schemas."""

from pydantic import BaseModel
from typing import Optional, List, Any


class PageParams(BaseModel):
    page: int = 1
    page_size: int = 20


class PageResponse(BaseModel):
    items: List[Any] = []
    total: int = 0
    page: int = 1
    page_size: int = 20
    total_pages: int = 0


class ApiResponse(BaseModel):
    success: bool = True
    message: str = "ok"
    data: Optional[Any] = None
