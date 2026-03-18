"""Follower snapshot service."""

import logging
from datetime import datetime, timedelta
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.follower_snapshot import FollowerSnapshot
from app.models.author import Author

logger = logging.getLogger(__name__)


async def record_daily_snapshot(db: AsyncSession, author_id: int) -> bool:
    """Record daily follower snapshot for an author.

    Returns True if snapshot was created, False if already exists for today.
    """
    author = await db.get(Author, author_id)
    if not author:
        return False

    # Check if snapshot already exists for today
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    existing = await db.execute(
        select(FollowerSnapshot).where(
            FollowerSnapshot.author_id == author_id,
            FollowerSnapshot.snapshot_date >= today
        )
    )
    if existing.scalar_one_or_none():
        return False

    # Create snapshot
    snapshot = FollowerSnapshot(
        author_id=author_id,
        follower_count=author.follower_count,
        snapshot_date=today
    )
    db.add(snapshot)
    await db.commit()
    logger.info(f"Created follower snapshot for author {author_id}: {author.follower_count}")
    return True


async def get_yesterday_growth(db: AsyncSession, author_id: int) -> dict:
    """Get yesterday's follower growth and trend.

    Returns:
        {
            "growth": int,  # Yesterday's growth
            "trend": float  # Growth rate compared to day before (%)
        }
    """
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday = today - timedelta(days=1)
    day_before = today - timedelta(days=2)

    # Get snapshots
    result = await db.execute(
        select(FollowerSnapshot).where(
            FollowerSnapshot.author_id == author_id,
            FollowerSnapshot.snapshot_date.in_([yesterday, day_before])
        ).order_by(FollowerSnapshot.snapshot_date.desc())
    )
    snapshots = list(result.scalars().all())

    if len(snapshots) < 2:
        return {"growth": 0, "trend": 0.0}

    yesterday_count = snapshots[0].follower_count
    day_before_count = snapshots[1].follower_count

    growth = yesterday_count - day_before_count

    # Calculate trend (growth rate change)
    if len(snapshots) >= 3:
        two_days_before_count = snapshots[2].follower_count
        prev_growth = day_before_count - two_days_before_count
        if prev_growth > 0:
            trend = ((growth - prev_growth) / prev_growth) * 100
        else:
            trend = 0.0
    else:
        trend = 0.0

    return {"growth": growth, "trend": round(trend, 2)}
