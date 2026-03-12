"""Utility helpers."""

import logging
import math
from datetime import datetime
from typing import Dict, Optional

logger = logging.getLogger(__name__)


def format_count(count: int) -> str:
    """Format a large number for display (e.g., 12345 -> 1.2w)."""
    if count >= 100_000_000:
        return f"{count / 100_000_000:.1f}亿"
    elif count >= 10_000:
        return f"{count / 10_000:.1f}w"
    elif count >= 1000:
        return f"{count / 1000:.1f}k"
    return str(count)


def hours_since(dt: datetime) -> float:
    """Calculate hours elapsed since a given datetime."""
    if dt is None:
        return float("inf")
    delta = datetime.utcnow() - dt
    return delta.total_seconds() / 3600


def calculate_pages(total: int, page_size: int) -> int:
    """Calculate total number of pages."""
    return math.ceil(total / page_size) if page_size > 0 else 0


# ═══════════════════════════════════════════════════════════════════════════
# Interaction weight utilities — centralised weighted engagement calculation.
#
# All services MUST use these functions instead of hardcoding weights.
# Defaults match the user-configured standard: digg=5, comment=10,
# share=2.5, collect=2.5.
# ═══════════════════════════════════════════════════════════════════════════

_DEFAULT_INTERACTION_WEIGHTS: Dict[str, float] = {
    "digg": 5.0,
    "comment": 10.0,
    "share": 2.5,
    "collect": 2.5,
}

_BASELINE_WEIGHT_SUM = 20.0

_BASELINE_THRESHOLDS: Dict[str, int] = {
    "super_viral": 200_000,
    "viral": 60_000,
    "hot": 20_000,
    "rising": 6_000,
}


def compute_weighted_engagement(
    digg: int = 0,
    comment: int = 0,
    share: int = 0,
    collect: int = 0,
    weights: Optional[Dict[str, float]] = None,
) -> float:
    """Compute weighted engagement using configured interaction weights.

    Args:
        digg/comment/share/collect: Raw interaction counts.
        weights: Interaction weight dict {"digg": x, "comment": y, ...}.
                 If None, uses the default standard weights.

    Returns:
        Weighted engagement total.
    """
    w = weights or _DEFAULT_INTERACTION_WEIGHTS
    return (
        (digg or 0) * w.get("digg", 5.0)
        + (comment or 0) * w.get("comment", 10.0)
        + (share or 0) * w.get("share", 2.5)
        + (collect or 0) * w.get("collect", 2.5)
    )


def estimate_viral_level(
    digg: int = 0,
    comment: int = 0,
    share: int = 0,
    collect: int = 0,
    weights: Optional[Dict[str, float]] = None,
) -> str:
    """Estimate viral level from raw data using configured interaction weights.

    Thresholds are scaled proportionally when the weight sum differs from
    the baseline (20.0).

    Returns one of: "super_viral", "viral", "hot", "rising", "normal".
    """
    w = weights or _DEFAULT_INTERACTION_WEIGHTS
    eng = compute_weighted_engagement(digg, comment, share, collect, w)

    w_sum = (
        w.get("digg", 5.0) + w.get("comment", 10.0)
        + w.get("share", 2.5) + w.get("collect", 2.5)
    )
    scale = w_sum / _BASELINE_WEIGHT_SUM if _BASELINE_WEIGHT_SUM > 0 else 1.0

    if eng >= _BASELINE_THRESHOLDS["super_viral"] * scale:
        return "super_viral"
    if eng >= _BASELINE_THRESHOLDS["viral"] * scale:
        return "viral"
    if eng >= _BASELINE_THRESHOLDS["hot"] * scale:
        return "hot"
    if eng >= _BASELINE_THRESHOLDS["rising"] * scale:
        return "rising"
    return "normal"


def scaled_viral_threshold(
    base_threshold: int = 10_000,
    weights: Optional[Dict[str, float]] = None,
) -> float:
    """Scale an absolute engagement threshold based on configured weights.

    Useful when a service needs a viral_threshold parameter that was originally
    calibrated for the baseline weight sum.
    """
    w = weights or _DEFAULT_INTERACTION_WEIGHTS
    w_sum = (
        w.get("digg", 5.0) + w.get("comment", 10.0)
        + w.get("share", 2.5) + w.get("collect", 2.5)
    )
    return base_threshold * (w_sum / _BASELINE_WEIGHT_SUM) if _BASELINE_WEIGHT_SUM > 0 else float(base_threshold)


async def load_interaction_weights(db) -> Dict[str, float]:
    """Load interaction weights from the global ViralConfig in the database.

    Falls back to _DEFAULT_INTERACTION_WEIGHTS if no DB config exists.
    """
    from app.services.viral_service import get_effective_config
    try:
        config = await get_effective_config(db, author_id=None)
        return config.get("interaction_weights", dict(_DEFAULT_INTERACTION_WEIGHTS))
    except Exception as e:
        logger.warning(f"Failed to load interaction weights from DB: {e}")
        return dict(_DEFAULT_INTERACTION_WEIGHTS)
