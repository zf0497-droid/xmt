"""Author group association model."""

from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Table
from sqlalchemy.sql import func
from app.database import Base


# Many-to-many association table
author_groups = Table(
    "author_groups",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("author_id", Integer, ForeignKey("authors.id", ondelete="CASCADE"), nullable=False),
    Column("group_name", String(100), nullable=False),
    Column("created_at", DateTime, server_default=func.now()),
)
