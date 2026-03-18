"""Author group management service."""

import logging
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.author_group import author_groups

logger = logging.getLogger(__name__)


async def add_author_to_group(db: AsyncSession, author_id: int, group_name: str) -> bool:
    """Add author to a group."""
    # Check if already in group
    existing = await db.execute(
        select(author_groups).where(
            author_groups.c.author_id == author_id,
            author_groups.c.group_name == group_name
        )
    )
    if existing.first():
        return False

    # Add to group
    await db.execute(
        author_groups.insert().values(author_id=author_id, group_name=group_name)
    )
    await db.commit()
    return True


async def remove_author_from_group(db: AsyncSession, author_id: int, group_name: str) -> bool:
    """Remove author from a group."""
    result = await db.execute(
        delete(author_groups).where(
            author_groups.c.author_id == author_id,
            author_groups.c.group_name == group_name
        )
    )
    await db.commit()
    return result.rowcount > 0


async def get_author_groups(db: AsyncSession, author_id: int) -> list[str]:
    """Get all groups an author belongs to."""
    result = await db.execute(
        select(author_groups.c.group_name).where(author_groups.c.author_id == author_id)
    )
    return [row[0] for row in result.all()]


async def get_all_group_names(db: AsyncSession) -> list[str]:
    """Get all unique group names."""
    result = await db.execute(
        select(author_groups.c.group_name).distinct()
    )
    return [row[0] for row in result.all()]
