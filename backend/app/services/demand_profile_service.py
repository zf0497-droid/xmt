"""Demand profile service — CRUD helpers for the demand_profiles table."""

from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def get_active_profile(db: AsyncSession) -> Optional[object]:
    """Return the currently active demand profile row, or None if none exists."""
    try:
        result = await db.execute(
            text("SELECT * FROM demand_profiles WHERE is_active = 1 ORDER BY id LIMIT 1")
        )
        row = result.mappings().first()
        return row
    except Exception as e:
        logger.error(f"[DemandProfile] get_active_profile error: {e}")
        return None


async def get_profile(db: AsyncSession, profile_id: int) -> Optional[object]:
    """Return a demand profile row by ID, or None if not found."""
    try:
        result = await db.execute(
            text("SELECT * FROM demand_profiles WHERE id = :id"),
            {"id": profile_id},
        )
        row = result.mappings().first()
        return row
    except Exception as e:
        logger.error(f"[DemandProfile] get_profile({profile_id}) error: {e}")
        return None
