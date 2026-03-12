"""Viral scoring configuration CRUD API."""

import asyncio
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, AsyncSessionLocal
from app.models.viral_config import ViralConfig
from app.models.author import Author
from app.services.viral_service import (
    get_effective_config,
    calculate_author_baseline,
    update_all_viral_scores,
    update_viral_scores_for_author,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/viral-config", tags=["viral-config"])


# ── Schemas ──────────────────────────────────────────────────────────────

class ViralConfigUpdate(BaseModel):
    weight_engagement: float = Field(35.0, ge=0, le=100)
    weight_velocity: float = Field(25.0, ge=0, le=100)
    weight_relative: float = Field(20.0, ge=0, le=100)
    weight_freshness: float = Field(20.0, ge=0, le=100)
    interaction_weight_digg: float = Field(5.0, ge=0, le=10)
    interaction_weight_comment: float = Field(10.0, ge=0, le=10)
    interaction_weight_share: float = Field(2.5, ge=0, le=10)
    interaction_weight_collect: float = Field(2.5, ge=0, le=10)
    threshold_super_viral: float = Field(90.0, ge=0, le=100)
    threshold_viral: float = Field(75.0, ge=0, le=100)
    threshold_hot: float = Field(55.0, ge=0, le=100)
    threshold_rising: float = Field(30.0, ge=0, le=100)
    anomaly_detection: bool = True
    anomaly_spike_ratio: float = Field(5.0, ge=1.0, le=50.0)
    anomaly_drop_ratio: float = Field(0.3, ge=0.01, le=1.0)


def _row_to_dict(row: ViralConfig) -> dict:
    return {
        "id": row.id,
        "author_id": row.author_id,
        "weight_engagement": row.weight_engagement,
        "weight_velocity": row.weight_velocity,
        "weight_relative": row.weight_relative,
        "weight_freshness": row.weight_freshness,
        "interaction_weight_digg": row.interaction_weight_digg if row.interaction_weight_digg is not None else 5.0,
        "interaction_weight_comment": row.interaction_weight_comment if row.interaction_weight_comment is not None else 10.0,
        "interaction_weight_share": row.interaction_weight_share if row.interaction_weight_share is not None else 2.5,
        "interaction_weight_collect": row.interaction_weight_collect if row.interaction_weight_collect is not None else 2.5,
        "threshold_super_viral": row.threshold_super_viral,
        "threshold_viral": row.threshold_viral,
        "threshold_hot": row.threshold_hot,
        "threshold_rising": row.threshold_rising,
        "anomaly_detection": row.anomaly_detection,
        "anomaly_spike_ratio": row.anomaly_spike_ratio,
        "anomaly_drop_ratio": row.anomaly_drop_ratio,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


# ── Global config ────────────────────────────────────────────────────────

@router.get("/global")
async def get_global_config(db: AsyncSession = Depends(get_db)):
    """Get the global default viral scoring config."""
    result = await db.execute(
        select(ViralConfig).where(ViralConfig.author_id.is_(None))
    )
    row = result.scalar_one_or_none()

    if row:
        return _row_to_dict(row)

    # Return hard-coded defaults (not yet persisted)
    return {
        "id": None,
        "author_id": None,
        "weight_engagement": 35.0,
        "weight_velocity": 25.0,
        "weight_relative": 20.0,
        "weight_freshness": 20.0,
        "interaction_weight_digg": 5.0,
        "interaction_weight_comment": 10.0,
        "interaction_weight_share": 2.5,
        "interaction_weight_collect": 2.5,
        "threshold_super_viral": 90.0,
        "threshold_viral": 75.0,
        "threshold_hot": 55.0,
        "threshold_rising": 30.0,
        "anomaly_detection": True,
        "anomaly_spike_ratio": 5.0,
        "anomaly_drop_ratio": 0.3,
        "created_at": None,
        "updated_at": None,
    }


@router.put("/global")
async def update_global_config(
    body: ViralConfigUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Create or update the global default viral scoring config."""
    result = await db.execute(
        select(ViralConfig).where(ViralConfig.author_id.is_(None))
    )
    row = result.scalar_one_or_none()

    if row:
        row.weight_engagement = body.weight_engagement
        row.weight_velocity = body.weight_velocity
        row.weight_relative = body.weight_relative
        row.weight_freshness = body.weight_freshness
        row.interaction_weight_digg = body.interaction_weight_digg
        row.interaction_weight_comment = body.interaction_weight_comment
        row.interaction_weight_share = body.interaction_weight_share
        row.interaction_weight_collect = body.interaction_weight_collect
        row.threshold_super_viral = body.threshold_super_viral
        row.threshold_viral = body.threshold_viral
        row.threshold_hot = body.threshold_hot
        row.threshold_rising = body.threshold_rising
        row.anomaly_detection = body.anomaly_detection
        row.anomaly_spike_ratio = body.anomaly_spike_ratio
        row.anomaly_drop_ratio = body.anomaly_drop_ratio
    else:
        row = ViralConfig(
            author_id=None,
            weight_engagement=body.weight_engagement,
            weight_velocity=body.weight_velocity,
            weight_relative=body.weight_relative,
            weight_freshness=body.weight_freshness,
            interaction_weight_digg=body.interaction_weight_digg,
            interaction_weight_comment=body.interaction_weight_comment,
            interaction_weight_share=body.interaction_weight_share,
            interaction_weight_collect=body.interaction_weight_collect,
            threshold_super_viral=body.threshold_super_viral,
            threshold_viral=body.threshold_viral,
            threshold_hot=body.threshold_hot,
            threshold_rising=body.threshold_rising,
            anomaly_detection=body.anomaly_detection,
            anomaly_spike_ratio=body.anomaly_spike_ratio,
            anomaly_drop_ratio=body.anomaly_drop_ratio,
        )
        db.add(row)

    await db.commit()
    await db.refresh(row)

    # Trigger background recalculation of all video scores
    # Must commit BEFORE this so the background session reads the new config
    async def _recalc_all():
        async with AsyncSessionLocal() as bg_db:
            try:
                count = await update_all_viral_scores(bg_db)
                logger.info(f"Global config saved, recalculated {count} video scores")
            except Exception as e:
                logger.error(f"Recalculation failed: {e}")

    asyncio.create_task(_recalc_all())

    result_dict = _row_to_dict(row)
    result_dict["recalculating"] = True
    result_dict["message"] = "配置已保存，正在后台重新评估所有作品"
    return result_dict


# ── Per-author config ────────────────────────────────────────────────────

@router.get("/author/{author_id}")
async def get_author_config(
    author_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get viral scoring config for a specific author.

    Returns the per-author override if it exists, otherwise the effective
    config (which falls through to global / defaults).
    Also includes the author's computed baseline data.
    """
    # Check author exists
    author_res = await db.execute(select(Author).where(Author.id == author_id))
    author = author_res.scalar_one_or_none()
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")

    # Per-author config
    result = await db.execute(
        select(ViralConfig).where(ViralConfig.author_id == author_id)
    )
    row = result.scalar_one_or_none()

    config_data = _row_to_dict(row) if row else None
    has_custom = row is not None

    # Effective config (for display if no custom)
    effective = await get_effective_config(db, author_id)

    # Author baseline
    baseline = await calculate_author_baseline(db, author_id)

    return {
        "has_custom": has_custom,
        "config": config_data,
        "effective": effective,
        "baseline": baseline,
        "author": {
            "id": author.id,
            "nickname": author.nickname,
            "follower_count": author.follower_count,
        },
    }


@router.put("/author/{author_id}")
async def update_author_config(
    author_id: int,
    body: ViralConfigUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Create or update per-author viral scoring config."""
    # Check author exists
    author_res = await db.execute(select(Author).where(Author.id == author_id))
    author = author_res.scalar_one_or_none()
    if not author:
        raise HTTPException(status_code=404, detail="Author not found")

    result = await db.execute(
        select(ViralConfig).where(ViralConfig.author_id == author_id)
    )
    row = result.scalar_one_or_none()

    if row:
        row.weight_engagement = body.weight_engagement
        row.weight_velocity = body.weight_velocity
        row.weight_relative = body.weight_relative
        row.weight_freshness = body.weight_freshness
        row.interaction_weight_digg = body.interaction_weight_digg
        row.interaction_weight_comment = body.interaction_weight_comment
        row.interaction_weight_share = body.interaction_weight_share
        row.interaction_weight_collect = body.interaction_weight_collect
        row.threshold_super_viral = body.threshold_super_viral
        row.threshold_viral = body.threshold_viral
        row.threshold_hot = body.threshold_hot
        row.threshold_rising = body.threshold_rising
        row.anomaly_detection = body.anomaly_detection
        row.anomaly_spike_ratio = body.anomaly_spike_ratio
        row.anomaly_drop_ratio = body.anomaly_drop_ratio
    else:
        row = ViralConfig(
            author_id=author_id,
            weight_engagement=body.weight_engagement,
            weight_velocity=body.weight_velocity,
            weight_relative=body.weight_relative,
            weight_freshness=body.weight_freshness,
            interaction_weight_digg=body.interaction_weight_digg,
            interaction_weight_comment=body.interaction_weight_comment,
            interaction_weight_share=body.interaction_weight_share,
            interaction_weight_collect=body.interaction_weight_collect,
            threshold_super_viral=body.threshold_super_viral,
            threshold_viral=body.threshold_viral,
            threshold_hot=body.threshold_hot,
            threshold_rising=body.threshold_rising,
            anomaly_detection=body.anomaly_detection,
            anomaly_spike_ratio=body.anomaly_spike_ratio,
            anomaly_drop_ratio=body.anomaly_drop_ratio,
        )
        db.add(row)

    await db.commit()
    await db.refresh(row)

    # Trigger background recalculation for this author
    # Must commit BEFORE this so the background session reads the new config
    async def _recalc_author():
        async with AsyncSessionLocal() as bg_db:
            try:
                count = await update_viral_scores_for_author(bg_db, author_id)
                await bg_db.commit()
                logger.info(f"Author {author_id} config saved, recalculated {count} video scores")
            except Exception as e:
                logger.error(f"Author recalculation failed: {e}")

    asyncio.create_task(_recalc_author())

    result_dict = _row_to_dict(row)
    result_dict["recalculating"] = True
    result_dict["message"] = "配置已保存，正在后台重新评估该作者作品"
    return result_dict


@router.delete("/author/{author_id}")
async def delete_author_config(
    author_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete per-author config (reverts to global defaults)."""
    result = await db.execute(
        select(ViralConfig).where(ViralConfig.author_id == author_id)
    )
    row = result.scalar_one_or_none()
    if not row:
        return {"success": True, "message": "No custom config existed"}

    await db.execute(
        delete(ViralConfig).where(ViralConfig.author_id == author_id)
    )

    # Trigger background recalculation for this author (now using global config)
    async def _recalc_author():
        async with AsyncSessionLocal() as bg_db:
            try:
                count = await update_viral_scores_for_author(bg_db, author_id)
                await bg_db.commit()
                logger.info(f"Author {author_id} config deleted, recalculated {count} video scores")
            except Exception as e:
                logger.error(f"Author recalculation failed: {e}")

    asyncio.create_task(_recalc_author())

    return {"success": True, "message": "已恢复全局默认，正在后台重新评估该作者作品"}
