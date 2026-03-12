"""Smart Viral Detection Engine — config-driven, baseline-adaptive scoring.

Scoring dimensions:
  1. Engagement Rate — video engagement vs author's historical average
  2. Growth Velocity — speed vs author's average velocity
  3. Relative Performance — vs author's recent output
  4. Freshness — time-weighted bonus with engagement boost

Features:
  - Per-author adaptive baselines (cached on authors table)
  - Configurable weights / thresholds (global + per-author)
  - Anomaly traffic detection (breakout hit / traffic drop)
  - Full score breakdown returned for transparency
"""

import json
import logging
import math
from datetime import datetime
from typing import Dict, List, Optional, Any

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.video import Video
from app.models.author import Author
from app.models.metrics import MetricsHistory
from app.models.viral_config import ViralConfig
from app.services.entity_ssot_service import upsert_author_ssot, upsert_video_ssot
from app.utils.helpers import hours_since

logger = logging.getLogger(__name__)

# ── Hard-coded fallback defaults (used when no DB config exists) ──────────

_DEFAULT_WEIGHTS = {
    "engagement": 35.0,
    "velocity": 25.0,
    "relative": 20.0,
    "freshness": 20.0,
}

_DEFAULT_THRESHOLDS = {
    "super_viral": 90.0,
    "viral": 75.0,
    "hot": 55.0,
    "rising": 30.0,
}

_DEFAULT_INTERACTION_WEIGHTS = {
    "digg": 5.0,
    "comment": 10.0,
    "share": 2.5,
    "collect": 2.5,
}

_DEFAULT_ANOMALY = {
    "enabled": True,
    "spike_ratio": 5.0,
    "drop_ratio": 0.3,
}


# ═══════════════════════════════════════════════════════════════════════════
# Config helpers
# ═══════════════════════════════════════════════════════════════════════════

async def get_effective_config(db: AsyncSession, author_id: Optional[int] = None) -> dict:
    """Return the effective config dict for a given author (or global).

    Priority: per-author config > global config > hard-coded defaults.
    """
    config_row = None
    if author_id is not None:
        result = await db.execute(
            select(ViralConfig).where(ViralConfig.author_id == author_id)
        )
        config_row = result.scalar_one_or_none()

    if config_row is None:
        # Fallback to global
        result = await db.execute(
            select(ViralConfig).where(ViralConfig.author_id.is_(None))
        )
        config_row = result.scalar_one_or_none()

    if config_row is None:
        # Hard-coded defaults
        return {
            "weights": dict(_DEFAULT_WEIGHTS),
            "thresholds": dict(_DEFAULT_THRESHOLDS),
            "interaction_weights": dict(_DEFAULT_INTERACTION_WEIGHTS),
            "anomaly": dict(_DEFAULT_ANOMALY),
        }

    return {
        "weights": {
            "engagement": config_row.weight_engagement,
            "velocity": config_row.weight_velocity,
            "relative": config_row.weight_relative,
            "freshness": config_row.weight_freshness,
        },
        "thresholds": {
            "super_viral": config_row.threshold_super_viral,
            "viral": config_row.threshold_viral,
            "hot": config_row.threshold_hot,
            "rising": config_row.threshold_rising,
        },
        "interaction_weights": {
            "digg": config_row.interaction_weight_digg if config_row.interaction_weight_digg is not None else 5.0,
            "comment": config_row.interaction_weight_comment if config_row.interaction_weight_comment is not None else 10.0,
            "share": config_row.interaction_weight_share if config_row.interaction_weight_share is not None else 2.5,
            "collect": config_row.interaction_weight_collect if config_row.interaction_weight_collect is not None else 2.5,
        },
        "anomaly": {
            "enabled": config_row.anomaly_detection,
            "spike_ratio": config_row.anomaly_spike_ratio,
            "drop_ratio": config_row.anomaly_drop_ratio,
        },
    }


def _classify_level(score: float, thresholds: dict) -> str:
    """Classify viral level based on score and configurable thresholds."""
    levels = [
        ("super_viral", thresholds.get("super_viral", 90)),
        ("viral", thresholds.get("viral", 75)),
        ("hot", thresholds.get("hot", 55)),
        ("rising", thresholds.get("rising", 30)),
    ]
    for level, threshold in levels:
        if score >= threshold:
            return level
    return "normal"


# ═══════════════════════════════════════════════════════════════════════════
# Author baseline
# ═══════════════════════════════════════════════════════════════════════════

def _video_interactions(v: Video, iw: Optional[dict] = None) -> float:
    """Weighted total interactions for a video.

    Args:
        v: Video object
        iw: Interaction weights dict with keys: digg, comment, share, collect.
            If None, uses default weights.
    """
    if iw is None:
        iw = _DEFAULT_INTERACTION_WEIGHTS
    return (
        v.digg_count * iw.get("digg", 1.0)
        + v.comment_count * iw.get("comment", 3.0)
        + v.share_count * iw.get("share", 5.0)
        + v.collect_count * iw.get("collect", 2.0)
    )


async def calculate_author_baseline(
    db: AsyncSession,
    author_id: int,
    interaction_weights: Optional[dict] = None,
) -> dict:
    """Compute (and cache) the author's baseline from recent 30 videos.

    Args:
        interaction_weights: Interaction weights dict. If None, uses defaults.

    Returns dict with:
      avg_engagement_rate, avg_interactions, avg_velocity, avg_play_rate, video_count
    """
    result = await db.execute(
        select(Video)
        .where(Video.author_id == author_id)
        .order_by(Video.publish_time.desc())
        .limit(30)
    )
    videos = list(result.scalars().all())

    # Get author for follower_count
    author_result = await db.execute(select(Author).where(Author.id == author_id))
    author = author_result.scalar_one_or_none()
    follower_count = author.follower_count if author and author.follower_count else 0

    if not videos:
        return {
            "avg_engagement_rate": 0.05,
            "avg_interactions": 10.0,
            "avg_velocity": 50.0,
            "avg_play_rate": 0.1,
            "video_count": 0,
        }

    all_engagement_rates = []
    all_interactions = []
    all_velocities = []
    all_play_rates = []

    iw = interaction_weights  # shorthand

    for v in videos:
        interactions = _video_interactions(v, iw)
        all_interactions.append(interactions)

        # Engagement rate: only meaningful when play_count > 0
        plays = v.play_count
        if plays > 0:
            eng_rate = interactions / plays
            all_engagement_rates.append(eng_rate)

        # Velocity: total interactions per hour
        if v.publish_time:
            hours = max(hours_since(v.publish_time), 1)
            velocity = interactions / hours
        else:
            velocity = 0
        all_velocities.append(velocity)

        # Play rate relative to followers
        if follower_count > 0 and plays > 0:
            all_play_rates.append(plays / follower_count)

    avg_eng = (sum(all_engagement_rates) / len(all_engagement_rates)) if all_engagement_rates else 0.05
    avg_interactions = sum(all_interactions) / len(all_interactions) if all_interactions else 10.0
    avg_vel = sum(all_velocities) / len(all_velocities)
    avg_play_rate = (sum(all_play_rates) / len(all_play_rates)) if all_play_rates else 0.1

    # Minimum floors to avoid divide-by-zero
    avg_eng = max(avg_eng, 0.001)
    avg_interactions = max(avg_interactions, 1.0)
    avg_vel = max(avg_vel, 1.0)
    avg_play_rate = max(avg_play_rate, 0.001)

    baseline = {
        "avg_engagement_rate": round(avg_eng, 6),
        "avg_interactions": round(avg_interactions, 2),
        "avg_velocity": round(avg_vel, 2),
        "avg_play_rate": round(avg_play_rate, 6),
        "video_count": len(videos),
    }

    # Cache on author row (reuse existing columns, semantic change only)
    if author:
        await upsert_author_ssot(
            db,
            sec_uid=author.sec_uid,
            baseline_engagement_rate=baseline["avg_engagement_rate"],
            baseline_digg_velocity=baseline["avg_velocity"],
            baseline_play_rate=baseline["avg_play_rate"],
            baseline_updated_at=datetime.utcnow(),
        )

    return baseline


# ═══════════════════════════════════════════════════════════════════════════
# Anomaly detection
# ═══════════════════════════════════════════════════════════════════════════

async def detect_anomaly(
    db: AsyncSession,
    video: Video,
    baseline: dict,
    anomaly_cfg: dict,
    interaction_weights: Optional[dict] = None,
) -> str:
    """Detect exceptional traffic patterns (based on interaction total velocity).

    Returns: "none" | "breakout_hit" | "traffic_drop"

    breakout_hit: video is performing far above the author's average — a positive
    signal indicating the content is resonating exceptionally well.  This should
    be surfaced as a recommendation highlight, NOT as a penalty.
    """
    if not anomaly_cfg.get("enabled", True):
        return "none"

    spike_ratio = anomaly_cfg.get("spike_ratio", 5.0)
    drop_ratio = anomaly_cfg.get("drop_ratio", 0.3)
    avg_velocity = baseline.get("avg_velocity", 50.0)
    iw = interaction_weights

    # Current velocity (total interactions per hour)
    if video.publish_time:
        hours = max(hours_since(video.publish_time), 1)
        current_velocity = _video_interactions(video, iw) / hours
    else:
        current_velocity = 0

    # Check spike: current velocity >> author average → breakout hit (positive!)
    if avg_velocity > 0 and current_velocity > avg_velocity * spike_ratio:
        return "breakout_hit"

    # Check recent metrics history for sudden drop
    result = await db.execute(
        select(MetricsHistory)
        .where(MetricsHistory.video_id == video.id)
        .order_by(MetricsHistory.recorded_at.desc())
        .limit(3)
    )
    history = list(result.scalars().all())

    if len(history) >= 2:
        latest = history[0]
        previous = history[1]
        time_diff_hours = max(
            (latest.recorded_at - previous.recorded_at).total_seconds() / 3600,
            0.1,
        )
        prev_interactions = _history_interactions(previous, iw)
        oldest_interactions = _history_interactions(history[2], iw) if len(history) >= 3 else 0
        prev_velocity = max(
            (prev_interactions - oldest_interactions) / time_diff_hours,
            1.0,
        )
        curr_velocity = (
            _history_interactions(latest, iw) - prev_interactions
        ) / time_diff_hours

        if prev_velocity > 10 and curr_velocity < prev_velocity * drop_ratio:
            return "traffic_drop"

    return "none"


# ═══════════════════════════════════════════════════════════════════════════
# Dimension scorers (baseline-adaptive)
# ═══════════════════════════════════════════════════════════════════════════

def _ratio_to_score(ratio: float) -> float:
    """Convert a ratio-to-baseline into a 0-100 score.

    Shared curve used by engagement, velocity, and relative dimensions.
    0.5x -> 20,  1x -> 40,  2x -> 65,  3x -> 80,  5x -> 92,  10x+ -> 100
    """
    if ratio >= 10:
        return 100.0
    elif ratio >= 5:
        return 92.0 + (ratio - 5) / 5 * 8
    elif ratio >= 3:
        return 80.0 + (ratio - 3) / 2 * 12
    elif ratio >= 2:
        return 65.0 + (ratio - 2) * 15
    elif ratio >= 1:
        return 40.0 + (ratio - 1) * 25
    elif ratio >= 0.5:
        return 20.0 + (ratio - 0.5) / 0.5 * 20
    else:
        return ratio / 0.5 * 20


def _calc_engagement(video: Video, baseline: dict, interaction_weights: Optional[dict] = None) -> dict:
    """Engagement dimension vs author baseline.

    Two modes depending on whether play_count is available:
      - play_count > 0: classic engagement rate (interactions / plays)
      - play_count == 0: fallback to interaction count vs author avg
    """
    interactions = _video_interactions(video, interaction_weights)
    plays = video.play_count

    if plays > 0:
        # Rate-based mode
        rate = interactions / plays
        avg_rate = baseline.get("avg_engagement_rate", 0.05)
        ratio = rate / max(avg_rate, 0.001)
        score = min(100.0, max(0.0, _ratio_to_score(ratio)))
        detail = f"互动率{rate*100:.1f}% (作者平均{avg_rate*100:.1f}%, {ratio:.1f}倍)"
    else:
        # Interaction-count mode (play_count unavailable)
        avg_interactions = baseline.get("avg_interactions", 10.0)
        ratio = interactions / max(avg_interactions, 1.0)
        score = min(100.0, max(0.0, _ratio_to_score(ratio)))
        detail = f"互动量{interactions} (作者平均{avg_interactions:.0f}, {ratio:.1f}倍, 无播放数据)"

    return {"score": round(score, 1), "detail": detail, "ratio": round(ratio, 2)}


def _history_interactions(h: MetricsHistory, iw: Optional[dict] = None) -> float:
    """Weighted total interactions from a metrics history snapshot."""
    if iw is None:
        iw = _DEFAULT_INTERACTION_WEIGHTS
    return (
        h.digg_count * iw.get("digg", 1.0)
        + h.comment_count * iw.get("comment", 3.0)
        + h.share_count * iw.get("share", 5.0)
        + h.collect_count * iw.get("collect", 2.0)
    )


async def _calc_velocity(
    db: AsyncSession, video: Video, baseline: dict,
    interaction_weights: Optional[dict] = None,
) -> dict:
    """Growth velocity (total interactions/h) vs author baseline."""
    avg_velocity = baseline.get("avg_velocity", 50.0)
    iw = interaction_weights

    # Try metrics history first
    result = await db.execute(
        select(MetricsHistory)
        .where(MetricsHistory.video_id == video.id)
        .order_by(MetricsHistory.recorded_at.desc())
        .limit(5)
    )
    history = list(result.scalars().all())

    if len(history) >= 2:
        latest = history[0]
        previous = history[1]
        time_diff_hours = max(
            (latest.recorded_at - previous.recorded_at).total_seconds() / 3600,
            0.1,
        )
        current_velocity = (
            _history_interactions(latest, iw) - _history_interactions(previous, iw)
        ) / time_diff_hours
    elif video.publish_time:
        hours = max(hours_since(video.publish_time), 1)
        current_velocity = _video_interactions(video, iw) / hours
    else:
        current_velocity = 0

    ratio = current_velocity / max(avg_velocity, 1.0)
    score = min(100.0, max(0.0, _ratio_to_score(ratio)))
    detail = f"互动增速{current_velocity:.0f}/h (作者平均{avg_velocity:.0f}/h, {ratio:.1f}倍)"

    return {"score": round(score, 1), "detail": detail, "velocity": current_velocity, "ratio": ratio}


def _calc_relative_performance(
    video: Video, author_videos: List[Video],
    interaction_weights: Optional[dict] = None,
) -> dict:
    """Relative performance vs author's recent videos (interaction total)."""
    if not author_videos or len(author_videos) < 2:
        return {
            "score": 50.0,
            "detail": "作者视频不足，使用默认中间值",
            "ratio": 1.0,
        }

    iw = interaction_weights

    # Use weighted total interactions for comparison
    interaction_values = sorted([_video_interactions(v, iw) for v in author_videos])
    median_interactions = interaction_values[len(interaction_values) // 2] if interaction_values else 1
    median_interactions = max(median_interactions, 1)

    video_interactions = _video_interactions(video, iw)
    ratio = video_interactions / median_interactions

    score = min(100.0, max(0.0, _ratio_to_score(ratio)))
    detail = f"互动总和为作者均值的{ratio:.1f}倍 ({video_interactions} vs 中位数{median_interactions})"

    return {"score": round(score, 1), "detail": detail, "ratio": round(ratio, 2)}


def _calc_freshness(video: Video, interaction_weights: Optional[dict] = None) -> dict:
    """Freshness score with decay + engagement boost."""
    if not video.publish_time:
        return {"score": 30.0, "detail": "未知发布时间"}

    hours = hours_since(video.publish_time)
    total_engagement = _video_interactions(video, interaction_weights)

    base_freshness = 100 * math.exp(-hours / 72)  # 72h half-life

    if hours > 0:
        engagement_per_hour = total_engagement / hours
        engagement_boost = min(30, engagement_per_hour / 50 * 30)
    else:
        engagement_boost = 30

    score = min(100.0, max(0.0, base_freshness + engagement_boost))

    if hours < 1:
        time_str = f"发布{int(hours*60)}分钟"
    elif hours < 24:
        time_str = f"发布{hours:.0f}小时"
    else:
        time_str = f"发布{hours/24:.1f}天"
    detail = time_str

    return {"score": round(score, 1), "detail": detail, "hours": round(hours, 1)}


# ═══════════════════════════════════════════════════════════════════════════
# Main scoring
# ═══════════════════════════════════════════════════════════════════════════

async def calculate_viral_score(
    db: AsyncSession,
    video: Video,
    author_videos: Optional[List[Video]] = None,
    baseline: Optional[dict] = None,
    config: Optional[dict] = None,
) -> Dict[str, Any]:
    """Calculate the viral score for a single video.

    Returns dict with:
      viral_score, viral_level, score_breakdown, anomaly_flag
    """
    # Load config if not provided
    if config is None:
        config = await get_effective_config(db, video.author_id)

    weights = config["weights"]
    thresholds = config["thresholds"]
    anomaly_cfg = config["anomaly"]
    iw = config.get("interaction_weights")  # interaction weights

    # Load baseline if not provided
    if baseline is None:
        baseline = await calculate_author_baseline(db, video.author_id, interaction_weights=iw)

    # Fetch author videos if not provided
    if author_videos is None:
        result = await db.execute(
            select(Video)
            .where(Video.author_id == video.author_id)
            .order_by(Video.publish_time.desc())
            .limit(30)
        )
        author_videos = list(result.scalars().all())

    # Calculate each dimension (pass interaction weights to all)
    engagement = _calc_engagement(video, baseline, interaction_weights=iw)
    velocity = await _calc_velocity(db, video, baseline, interaction_weights=iw)
    relative = _calc_relative_performance(video, author_videos, interaction_weights=iw)
    freshness = _calc_freshness(video, interaction_weights=iw)

    # Normalize weights to fractions
    w_total = (
        weights["engagement"]
        + weights["velocity"]
        + weights["relative"]
        + weights["freshness"]
    )
    if w_total <= 0:
        w_total = 100.0

    w_eng = weights["engagement"] / w_total
    w_vel = weights["velocity"] / w_total
    w_rel = weights["relative"] / w_total
    w_fre = weights["freshness"] / w_total

    # Weighted sum
    total = (
        engagement["score"] * w_eng
        + velocity["score"] * w_vel
        + relative["score"] * w_rel
        + freshness["score"] * w_fre
    )
    total = min(100.0, max(0.0, total))

    # Anomaly detection
    anomaly_flag = await detect_anomaly(db, video, baseline, anomaly_cfg, interaction_weights=iw)

    # If breakout hit (far above author average), boost score by 10% as a reward
    if anomaly_flag == "breakout_hit":
        total = min(100.0, total * 1.1)

    viral_level = _classify_level(total, thresholds)

    score_breakdown = {
        "engagement": {
            "score": engagement["score"],
            "weight": weights["engagement"],
            "detail": engagement["detail"],
        },
        "velocity": {
            "score": velocity["score"],
            "weight": weights["velocity"],
            "detail": velocity["detail"],
        },
        "relative": {
            "score": relative["score"],
            "weight": weights["relative"],
            "detail": relative["detail"],
        },
        "freshness": {
            "score": freshness["score"],
            "weight": weights["freshness"],
            "detail": freshness["detail"],
        },
    }

    return {
        "viral_score": round(total, 1),
        "viral_level": viral_level,
        "score_breakdown": score_breakdown,
        "anomaly_flag": anomaly_flag,
    }


# ═══════════════════════════════════════════════════════════════════════════
# Batch update helpers
# ═══════════════════════════════════════════════════════════════════════════

async def update_viral_scores_for_author(db: AsyncSession, author_id: int) -> int:
    """Recalculate viral scores for all videos of an author."""
    # Pre-compute baseline and config once
    config = await get_effective_config(db, author_id)
    iw = config.get("interaction_weights")
    baseline = await calculate_author_baseline(db, author_id, interaction_weights=iw)

    result = await db.execute(
        select(Video)
        .where(Video.author_id == author_id)
        .order_by(Video.publish_time.desc())
        .limit(30)
    )
    author_videos = list(result.scalars().all())

    updated = 0
    for video in author_videos:
        scoring = await calculate_viral_score(
            db, video, author_videos, baseline, config
        )
        await upsert_video_ssot(
            db,
            aweme_id=video.aweme_id,
            author_id=video.author_id,
            viral_score=scoring["viral_score"],
            viral_level=scoring["viral_level"],
            anomaly_flag=scoring["anomaly_flag"],
            score_detail=json.dumps(scoring["score_breakdown"], ensure_ascii=False),
            score_updated_at=datetime.utcnow(),
        )
        updated += 1

    return updated


async def update_all_viral_scores(db: AsyncSession) -> int:
    """Recalculate viral scores for all videos."""
    result = await db.execute(select(Author.id))
    author_ids = [row[0] for row in result.all()]

    total_updated = 0
    for aid in author_ids:
        count = await update_viral_scores_for_author(db, aid)
        total_updated += count

    await db.commit()
    return total_updated
