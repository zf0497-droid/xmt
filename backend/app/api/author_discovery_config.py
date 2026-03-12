"""Author discovery configuration CRUD API + deep analysis triggers.

Manages AuthorDiscoveryConfig (7-dimension weights for demand-driven author scoring)
and exposes endpoints to trigger deep analysis / batch scoring.
"""

import asyncio
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, AsyncSessionLocal
from app.models.author_discovery_config import AuthorDiscoveryConfig
from app.models.demand_profile import DemandProfile
from app.models.discovered_author import DiscoveredAuthor

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/author-discovery-config", tags=["author-discovery-config"])


# ── Schemas ──────────────────────────────────────────────────────────────

class ConfigUpdate(BaseModel):
    """Schema for creating / updating an AuthorDiscoveryConfig."""
    w_content_alignment: float = Field(0.25, ge=0, le=1.0)
    w_conversion_power: float = Field(0.20, ge=0, le=1.0)
    w_viral_reproduction: float = Field(0.15, ge=0, le=1.0)
    w_low_fan_viral: float = Field(0.15, ge=0, le=1.0)
    w_engagement_quality: float = Field(0.10, ge=0, le=1.0)
    w_update_activity: float = Field(0.10, ge=0, le=1.0)
    w_negative_filter: float = Field(0.05, ge=0, le=1.0)

    low_fan_ceiling: int = Field(10000, ge=500, le=100000)
    low_fan_ultra_low: int = Field(500, ge=0, le=10000)
    low_fan_low: int = Field(1000, ge=0, le=10000)
    low_fan_small: int = Field(5000, ge=0, le=50000)

    threshold_strong_match: float = Field(75.0, ge=0, le=100)
    threshold_potential: float = Field(55.0, ge=0, le=100)
    threshold_normal: float = Field(35.0, ge=0, le=100)

    auto_deep_analysis: bool = True
    auto_deep_threshold: float = Field(50.0, ge=0, le=100)
    max_deep_per_cycle: int = Field(10, ge=1, le=50)


# ── Presets ──────────────────────────────────────────────────────────────

PRESETS = {
    "conversion": {
        "name": "conversion",
        "label": "获客导向",
        "w_content_alignment": 0.30,
        "w_conversion_power": 0.25,
        "w_viral_reproduction": 0.15,
        "w_low_fan_viral": 0.10,
        "w_engagement_quality": 0.10,
        "w_update_activity": 0.05,
        "w_negative_filter": 0.05,
    },
    "content": {
        "name": "content",
        "label": "内容学习",
        "w_content_alignment": 0.15,
        "w_conversion_power": 0.10,
        "w_viral_reproduction": 0.25,
        "w_low_fan_viral": 0.20,
        "w_engagement_quality": 0.15,
        "w_update_activity": 0.10,
        "w_negative_filter": 0.05,
    },
    "balanced": {
        "name": "balanced",
        "label": "均衡模式",
        "w_content_alignment": 0.17,
        "w_conversion_power": 0.17,
        "w_viral_reproduction": 0.15,
        "w_low_fan_viral": 0.15,
        "w_engagement_quality": 0.14,
        "w_update_activity": 0.12,
        "w_negative_filter": 0.10,
    },
}


def _row_to_dict(row: AuthorDiscoveryConfig) -> dict:
    return {
        "id": row.id,
        "demand_profile_id": row.demand_profile_id,
        "name": row.name,
        "w_content_alignment": row.w_content_alignment,
        "w_conversion_power": row.w_conversion_power,
        "w_viral_reproduction": row.w_viral_reproduction,
        "w_low_fan_viral": row.w_low_fan_viral,
        "w_engagement_quality": row.w_engagement_quality,
        "w_update_activity": row.w_update_activity,
        "w_negative_filter": row.w_negative_filter,
        "low_fan_ceiling": row.low_fan_ceiling,
        "low_fan_ultra_low": row.low_fan_ultra_low,
        "low_fan_low": row.low_fan_low,
        "low_fan_small": row.low_fan_small,
        "threshold_strong_match": row.threshold_strong_match,
        "threshold_potential": row.threshold_potential,
        "threshold_normal": row.threshold_normal,
        "auto_deep_analysis": row.auto_deep_analysis,
        "auto_deep_threshold": row.auto_deep_threshold,
        "max_deep_per_cycle": row.max_deep_per_cycle,
        "is_active": row.is_active,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _default_dict() -> dict:
    """Return hard-coded defaults when no config exists yet."""
    return {
        "id": None,
        "demand_profile_id": None,
        "name": "default",
        "w_content_alignment": 0.25,
        "w_conversion_power": 0.20,
        "w_viral_reproduction": 0.15,
        "w_low_fan_viral": 0.15,
        "w_engagement_quality": 0.10,
        "w_update_activity": 0.10,
        "w_negative_filter": 0.05,
        "low_fan_ceiling": 10000,
        "low_fan_ultra_low": 500,
        "low_fan_low": 1000,
        "low_fan_small": 5000,
        "threshold_strong_match": 75.0,
        "threshold_potential": 55.0,
        "threshold_normal": 35.0,
        "auto_deep_analysis": True,
        "auto_deep_threshold": 50.0,
        "max_deep_per_cycle": 10,
        "is_active": True,
        "created_at": None,
        "updated_at": None,
    }


# ── GET / PUT global config ──────────────────────────────────────────────

@router.get("")
async def get_config(db: AsyncSession = Depends(get_db)):
    """Get the global author discovery config (or defaults if none exists)."""
    result = await db.execute(
        select(AuthorDiscoveryConfig).where(
            AuthorDiscoveryConfig.demand_profile_id == None,  # noqa: E711
            AuthorDiscoveryConfig.is_active == True,
        )
    )
    row = result.scalar_one_or_none()

    data = _row_to_dict(row) if row else _default_dict()
    data["presets"] = {k: v["label"] for k, v in PRESETS.items()}
    return data


@router.put("")
async def update_config(
    body: ConfigUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Create or update the global author discovery config.

    Triggers background recalculation of all demand match scores.
    """
    result = await db.execute(
        select(AuthorDiscoveryConfig).where(
            AuthorDiscoveryConfig.demand_profile_id == None,  # noqa: E711
            AuthorDiscoveryConfig.is_active == True,
        )
    )
    row = result.scalar_one_or_none()

    if row:
        for field in body.model_fields:
            setattr(row, field, getattr(body, field))
    else:
        row = AuthorDiscoveryConfig(
            demand_profile_id=None,
            name="custom",
            **body.model_dump(),
        )
        db.add(row)

    await db.commit()
    await db.refresh(row)

    # Trigger background recalculation
    asyncio.create_task(_bg_recalculate_scores())

    result_dict = _row_to_dict(row)
    result_dict["recalculating"] = True
    result_dict["message"] = "配置已保存，正在后台重新评估所有已发现作者"
    return result_dict


# ── Presets ──────────────────────────────────────────────────────────────

@router.post("/presets/{preset_name}")
async def load_preset(
    preset_name: str,
    db: AsyncSession = Depends(get_db),
):
    """Load a preset configuration by name (conversion / content / balanced)."""
    preset = PRESETS.get(preset_name)
    if not preset:
        raise HTTPException(
            status_code=404,
            detail=f"预设 '{preset_name}' 不存在，可选: {', '.join(PRESETS.keys())}",
        )

    result = await db.execute(
        select(AuthorDiscoveryConfig).where(
            AuthorDiscoveryConfig.demand_profile_id == None,  # noqa: E711
            AuthorDiscoveryConfig.is_active == True,
        )
    )
    row = result.scalar_one_or_none()

    weight_fields = [k for k in preset if k.startswith("w_")]

    if row:
        row.name = preset["name"]
        for field in weight_fields:
            setattr(row, field, preset[field])
    else:
        row = AuthorDiscoveryConfig(
            demand_profile_id=None,
            name=preset["name"],
            **{k: v for k, v in preset.items() if k.startswith("w_")},
        )
        db.add(row)

    await db.commit()
    await db.refresh(row)

    # Trigger background recalculation
    asyncio.create_task(_bg_recalculate_scores())

    result_dict = _row_to_dict(row)
    result_dict["preset_applied"] = preset_name
    result_dict["recalculating"] = True
    result_dict["message"] = f"已切换到「{preset['label']}」预设，正在后台重新评估"
    return result_dict


# ── Deep analysis ────────────────────────────────────────────────────────

@router.post("/deep-analyze/{sec_uid}")
async def deep_analyze_author(
    sec_uid: str,
    db: AsyncSession = Depends(get_db),
):
    """Trigger a deep analysis for a single discovered author.

    Fetches the author's videos, extracts transcripts, collects comments,
    and produces a comprehensive 7-dimension demand match score.
    """
    from app.services.demand_profile_service import get_active_profile
    from app.services.author_demand_match_service import (
        apply_deep_score_to_author,
        get_active_discovery_config,
    )

    profile = await get_active_profile(db)
    if not profile:
        raise HTTPException(status_code=400, detail="请先配置并激活一个需求配置")

    config = await get_active_discovery_config(db, profile.id)

    # Run deep analysis (may take 10-30s due to API calls)
    result = await apply_deep_score_to_author(db, sec_uid, profile, config)
    await db.commit()

    if "error" in result:
        raise HTTPException(status_code=422, detail=result["error"])

    return {
        "success": True,
        "sec_uid": sec_uid,
        "mode": result.get("mode", "deep"),
        "demand_match_score": result["demand_match_score"],
        "demand_match_label": result["demand_match_label"],
        "demand_match_reason": result["demand_match_reason"],
        "analyzed_video_count": result["analyzed_video_count"],
        "scores": {
            "content_alignment": result["content_alignment_score"],
            "conversion_power": result["conversion_power_score"],
            "viral_reproduction": result["viral_reproduction_score"],
            "low_fan_viral": result["low_fan_viral_score"],
            "engagement_quality": result["engagement_quality_score"],
            "update_activity": result["update_activity_score"],
            "negative_filter": result["negative_filter_score"],
        },
        "score_details": result.get("score_details", {}),
    }


# ── Batch scoring ────────────────────────────────────────────────────────

@router.post("/batch-score")
async def batch_score(
    db: AsyncSession = Depends(get_db),
):
    """Trigger a batch quick-score of all discovered authors against the active demand profile."""
    from app.services.demand_profile_service import get_active_profile
    from app.services.author_demand_match_service import batch_quick_score

    profile = await get_active_profile(db)
    if not profile:
        raise HTTPException(status_code=400, detail="请先配置并激活一个需求配置")

    try:
        result = await batch_quick_score(db, profile)
        await db.commit()
    except Exception as e:
        logger.error(f"Batch score failed: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"评分过程出错: {str(e)[:200]}。请稍后重试。",
        )

    return {
        "success": True,
        "scored": result["scored"],
        "errors": result["errors"],
        "total": result["total"],
        "message": f"已完成 {result['scored']} 位作者的需求匹配评分",
    }


# ── Stats ────────────────────────────────────────────────────────────────

@router.get("/stats")
async def get_discovery_stats(db: AsyncSession = Depends(get_db)):
    """Get statistics about demand-scored discovered authors."""
    from sqlalchemy import func

    total = await db.execute(select(func.count(DiscoveredAuthor.id)))
    total_count = total.scalar() or 0

    scored = await db.execute(
        select(func.count(DiscoveredAuthor.id)).where(
            DiscoveredAuthor.demand_match_score > 0
        )
    )
    scored_count = scored.scalar() or 0

    strong = await db.execute(
        select(func.count(DiscoveredAuthor.id)).where(
            DiscoveredAuthor.demand_match_label == "strong_match"
        )
    )
    strong_count = strong.scalar() or 0

    potential = await db.execute(
        select(func.count(DiscoveredAuthor.id)).where(
            DiscoveredAuthor.demand_match_label == "potential"
        )
    )
    potential_count = potential.scalar() or 0

    deep_analyzed = await db.execute(
        select(func.count(DiscoveredAuthor.id)).where(
            DiscoveredAuthor.deep_analyzed_at != None  # noqa: E711
        )
    )
    deep_count = deep_analyzed.scalar() or 0

    return {
        "total_discovered": total_count,
        "demand_scored": scored_count,
        "strong_match": strong_count,
        "potential": potential_count,
        "deep_analyzed": deep_count,
    }


# ═══════════════════════════════════════════════════════════════════════════
# Author Recommendation Review Queue
# ═══════════════════════════════════════════════════════════════════════════

class AuthorRecStatusUpdate(BaseModel):
    status: str  # pending | approved | dismissed | monitoring | irrelevant


@router.get("/recommendations/pending")
async def list_pending_author_recommendations(
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    """List pending author recommendations for the review queue.

    Returns author recommendations sorted by demand_match_score descending,
    with all scoring details for the frontend to display.
    """
    from app.models.author_recommendation import AuthorRecommendation
    from sqlalchemy import func

    query = (
        select(AuthorRecommendation)
        .where(AuthorRecommendation.status == "pending")
        .order_by(AuthorRecommendation.demand_match_score.desc())
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(query)
    recs = list(result.scalars().all())

    # Mark as no longer new
    for rec in recs:
        if rec.is_new:
            rec.is_new = False
    await db.flush()

    # Count total pending
    count_result = await db.execute(
        select(func.count(AuthorRecommendation.id)).where(
            AuthorRecommendation.status == "pending"
        )
    )
    total = count_result.scalar() or 0

    # Batch-load related DiscoveredAuthor records for LLM evaluation fields
    from app.models.discovered_author import DiscoveredAuthor
    da_ids = [rec.discovered_author_id for rec in recs if rec.discovered_author_id]
    da_map: dict = {}
    if da_ids:
        da_result = await db.execute(
            select(DiscoveredAuthor).where(DiscoveredAuthor.id.in_(da_ids))
        )
        for da in da_result.scalars().all():
            da_map[da.id] = da

    items = []
    for rec in recs:
        da = da_map.get(rec.discovered_author_id)
        items.append({
            "id": rec.id,
            "discovered_author_id": rec.discovered_author_id,
            "sec_uid": rec.sec_uid,
            "nickname": rec.nickname,
            "avatar_url": rec.avatar_url,
            "follower_count": rec.follower_count,
            "demand_match_score": rec.demand_match_score,
            "demand_match_label": rec.demand_match_label,
            "reason": rec.reason,
            "analyzed_video_count": rec.analyzed_video_count,
            "analysis_mode": rec.analysis_mode,
            "trigger_source": rec.trigger_source,
            "scores": {
                "content_alignment": rec.content_alignment_score,
                "conversion_power": rec.conversion_power_score,
                "viral_reproduction": rec.viral_reproduction_score,
                "low_fan_viral": rec.low_fan_viral_score,
                "engagement_quality": rec.engagement_quality_score,
                "update_activity": rec.update_activity_score,
                "negative_filter": rec.negative_filter_score,
            },
            # LLM evaluation fields from DiscoveredAuthor
            "filter_result": getattr(da, "filter_result", "") if da else "",
            "conversion_power_index": getattr(da, "conversion_power_index", 0.0) if da else 0.0,
            "intent_comment_ratio": getattr(da, "intent_comment_ratio", 0.0) if da else 0.0,
            "intent_comment_summary": getattr(da, "intent_comment_summary", "") if da else "",
            # Quality evaluation metrics from DiscoveredAuthor
            "avg_content_score": round(getattr(da, "avg_content_score", 0) or 0, 2) if da else 0,
            "avg_effect_metric": round(getattr(da, "avg_effect_metric", 0) or 0, 4) if da else 0,
            "quality_work_count": getattr(da, "quality_work_count", 0) or 0 if da else 0,
            "quality_work_ratio": round(getattr(da, "quality_work_ratio", 0) or 0, 3) if da else 0,
            "content_type_primary": getattr(da, "content_type_primary", "") or "" if da else "",
            "status": rec.status,
            "created_at": rec.created_at.isoformat() if rec.created_at else None,
        })

    return {"items": items, "total": total}


@router.put("/recommendations/{rec_id}/status")
async def update_author_recommendation_status(
    rec_id: int,
    data: AuthorRecStatusUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update an author recommendation's review status.

    Special handling for 'monitoring': triggers adding the author to the monitoring list.
    """
    from app.models.author_recommendation import AuthorRecommendation
    from datetime import datetime

    result = await db.execute(
        select(AuthorRecommendation).where(AuthorRecommendation.id == rec_id)
    )
    rec = result.scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="推荐记录不存在")

    rec.status = data.status
    rec.reviewed_at = datetime.utcnow()

    added_author = None

    # If approved / monitoring, also add to monitored authors
    if data.status in ("approved", "monitoring"):
        rec.status = "monitoring"  # Normalize to monitoring
        try:
            from app.models.author import Author
            from app.services.author_service import add_author

            # Check if already monitored
            existing_author = await db.execute(
                select(Author).where(Author.sec_uid == rec.sec_uid)
            )
            if existing_author.scalar_one_or_none():
                # Already monitored — just mark discovered as monitored
                from app.models.discovered_author import DiscoveredAuthor as DA
                da_result = await db.execute(select(DA).where(DA.sec_uid == rec.sec_uid))
                da = da_result.scalar_one_or_none()
                if da:
                    da.is_monitored = True
                    added_author = type("Author", (), {"id": da.id, "nickname": da.nickname})()
            else:
                added_author = await add_author(
                    db,
                    url=f"https://www.douyin.com/user/{rec.sec_uid}",
                    group_name="discovery",
                )
                # Mark DiscoveredAuthor as monitored
                da_result = await db.execute(
                    select(DiscoveredAuthor).where(DiscoveredAuthor.sec_uid == rec.sec_uid)
                )
                da = da_result.scalar_one_or_none()
                if da:
                    da.is_monitored = True
        except Exception as e:
            logger.warning(f"Failed to add author {rec.sec_uid} to monitoring: {e}")

    await db.commit()

    return {
        "ok": True,
        "status": rec.status,
        "added_author": {
            "id": added_author.id,
            "nickname": added_author.nickname,
        } if added_author else None,
    }


@router.get("/recommendations/stats")
async def author_recommendation_stats(db: AsyncSession = Depends(get_db)):
    """Get author recommendation pipeline statistics."""
    from app.models.author_recommendation import AuthorRecommendation
    from sqlalchemy import func

    result = await db.execute(
        select(AuthorRecommendation.status, func.count(AuthorRecommendation.id))
        .group_by(AuthorRecommendation.status)
    )
    status_counts = {row[0]: row[1] for row in result.all()}

    # Count new (unseen) recommendations
    new_result = await db.execute(
        select(func.count(AuthorRecommendation.id)).where(
            AuthorRecommendation.is_new == True,
            AuthorRecommendation.status == "pending",
        )
    )
    new_count = new_result.scalar() or 0

    return {
        "pending": status_counts.get("pending", 0),
        "monitoring": status_counts.get("monitoring", 0),
        "approved": status_counts.get("approved", 0),
        "dismissed": status_counts.get("dismissed", 0),
        "irrelevant": status_counts.get("irrelevant", 0),
        "total": sum(status_counts.values()),
        "new_count": new_count,
    }


# ── Background helpers ───────────────────────────────────────────────────

async def _bg_recalculate_scores():
    """Background task: recalculate all demand match scores with current config."""
    async with AsyncSessionLocal() as db:
        try:
            from app.services.demand_profile_service import get_active_profile
            from app.services.author_demand_match_service import recalculate_all_demand_scores

            profile = await get_active_profile(db)
            if not profile:
                logger.info("[AuthorDiscoveryConfig] No active profile, skipping recalculation")
                return

            count = await recalculate_all_demand_scores(db, profile)
            await db.commit()
            logger.info(f"[AuthorDiscoveryConfig] Recalculated demand scores for {count} authors")
        except Exception as e:
            logger.error(f"[AuthorDiscoveryConfig] Recalculation failed: {e}")
