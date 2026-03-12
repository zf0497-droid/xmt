"""LLM-powered content quality evaluation service.

⚠️ DEPRECATED - 计划在Phase 1清理中移除
此服务功能与work_quality_service重叠，且无活跃调用方。

Implements 4-dimensional quality scoring independent of interaction data:
  1. hook_power (吸引力) — Opening hook effectiveness
  2. conversion_power (转化力) — Pain points, value proposition, trust signals
  3. reuse_value (复用价值) — Adaptability for enterprise content
  4. emotional_drive (情感驱动力) — Ability to trigger user action

Each dimension: 0-100 score.
Overall quality_score = weighted average of 4 dimensions.

Supports custom evaluation instructions from DemandProfile.quality_eval_instructions.
Uses STANDARD model slot for deep quality analysis.
"""

import asyncio
import json
import logging
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.video import Video
from app.models.demand_profile import DemandProfile
from app.services.llm_service import chat_completion, ModelSlot

logger = logging.getLogger(__name__)

# Default dimension weights
DEFAULT_QUALITY_WEIGHTS = {
    "hook_power": 0.25,
    "conversion_power": 0.30,
    "reuse_value": 0.25,
    "emotional_drive": 0.20,
}

# Concurrency for batch evaluation
EVAL_SEMAPHORE = asyncio.Semaphore(3)


async def evaluate_content_quality(
    transcript: str,
    video_desc: str = "",
    profile: Optional[DemandProfile] = None,
    industry: str = "",
    metrics_summary: str = "",
) -> Dict:
    """Evaluate content quality using LLM with 4-dimensional scoring.

    Args:
        transcript: Video transcript or description text.
        video_desc: Video title/description for additional context.
        profile: Optional DemandProfile for custom instructions.
        industry: Industry context string.
        metrics_summary: Optional engagement metrics for context.

    Returns:
        Dict with hook_power, conversion_power, reuse_value, emotional_drive,
        quality_score, overall_score, analysis.
    """
    if not transcript and not video_desc:
        return _empty_result()

    content_text = transcript if transcript else video_desc
    if len(content_text) < 10:
        return _empty_result()

    # Build custom instructions block
    custom_instructions = ""
    if profile and profile.quality_eval_instructions:
        custom_instructions = f"\n\n**用户自定义评分指令**：\n{profile.quality_eval_instructions}"

    prompt = f"""你是一个短视频内容质量评估专家。请从以下4个维度独立评估这条视频文案的质量。
注意：评分应完全基于文案本身的质量，与互动数据无关。即使是零播放的内容，如果文案优秀，也应给高分。

**行业背景**：{industry or '通用'}
**视频标题**：{video_desc[:200] if video_desc else '无'}
{f'**互动数据参考**：{metrics_summary}' if metrics_summary else ''}

**视频文案**：
{content_text[:3000]}
{custom_instructions}

请从以下4个维度评分（0-100分），并给出简要理由：

1. **吸引力 (hook_power)**：开头3秒是否抓人？是否有悬念、冲突、痛点直击？
2. **转化力 (conversion_power)**：是否触达痛点？价值承诺是否清晰？信任话术是否到位？是否有明确CTA？
3. **复用价值 (reuse_value)**：框架是否可复用？是否适合改编为企业自有内容？是否有通用性？
4. **情感驱动力 (emotional_drive)**：是否激发好奇/焦虑/渴望/共鸣？是否能驱动用户行动（评论/私信/收藏）？

请返回JSON格式，不要任何其他内容：
{{
  "hook_power": {{"score": 0-100, "reason": "简要理由"}},
  "conversion_power": {{"score": 0-100, "reason": "简要理由"}},
  "reuse_value": {{"score": 0-100, "reason": "简要理由"}},
  "emotional_drive": {{"score": 0-100, "reason": "简要理由"}},
  "overall_analysis": "一句话总结这条内容的核心价值和改进方向"
}}"""

    try:
        async with EVAL_SEMAPHORE:
            response = await chat_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=1000,
                task_type="content_quality_eval",
            )

        # Parse JSON response
        text = response.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

        data = json.loads(text)

        # Extract scores
        hook = data.get("hook_power", {})
        conv = data.get("conversion_power", {})
        reuse = data.get("reuse_value", {})
        emotional = data.get("emotional_drive", {})

        hook_score = _clamp(hook.get("score", 0))
        conv_score = _clamp(conv.get("score", 0))
        reuse_score = _clamp(reuse.get("score", 0))
        emotional_score = _clamp(emotional.get("score", 0))

        # Calculate weighted quality score
        w = DEFAULT_QUALITY_WEIGHTS
        quality_score = (
            hook_score * w["hook_power"]
            + conv_score * w["conversion_power"]
            + reuse_score * w["reuse_value"]
            + emotional_score * w["emotional_drive"]
        )

        return {
            "hook_power": hook_score,
            "hook_power_reason": hook.get("reason", ""),
            "conversion_power": conv_score,
            "conversion_power_reason": conv.get("reason", ""),
            "reuse_value": reuse_score,
            "reuse_value_reason": reuse.get("reason", ""),
            "emotional_drive": emotional_score,
            "emotional_drive_reason": emotional.get("reason", ""),
            "quality_score": round(quality_score, 1),
            "overall_analysis": data.get("overall_analysis", ""),
        }

    except json.JSONDecodeError as e:
        logger.warning(f"Content quality eval JSON parse failed: {e}")
        return _empty_result()
    except Exception as e:
        logger.warning(f"Content quality eval failed: {e}")
        return _empty_result()


async def batch_evaluate_videos(
    db: AsyncSession,
    video_ids: List[int],
    profile: Optional[DemandProfile] = None,
) -> List[Dict]:
    """Batch evaluate content quality for multiple videos.

    Args:
        db: Database session.
        video_ids: List of video IDs to evaluate.
        profile: Optional active DemandProfile.

    Returns:
        List of evaluation results.
    """
    results = []

    for vid_id in video_ids:
        try:
            video_result = await db.execute(
                select(Video).where(Video.id == vid_id)
            )
            video = video_result.scalar_one_or_none()
            if not video:
                results.append({"video_id": vid_id, "error": "视频不存在"})
                continue

            transcript = video.transcript or ""
            desc = video.desc or ""

            if not transcript and not desc:
                results.append({"video_id": vid_id, "error": "无文案内容"})
                continue

            # Build metrics summary
            metrics = _build_metrics_summary(video)

            # Get industry from profile
            industry = profile.goal_type if profile else ""

            eval_result = await evaluate_content_quality(
                transcript=transcript,
                video_desc=desc,
                profile=profile,
                industry=industry,
                metrics_summary=metrics,
            )
            eval_result["video_id"] = vid_id
            results.append(eval_result)

        except Exception as e:
            logger.warning(f"Quality eval failed for video {vid_id}: {e}")
            results.append({"video_id": vid_id, "error": str(e)})

    return results


def _build_metrics_summary(video: Video) -> str:
    """Build a human-readable metrics summary for a video."""
    parts = []
    if video.digg_count:
        parts.append(f"点赞{video.digg_count}")
    if video.comment_count:
        parts.append(f"评论{video.comment_count}")
    if video.share_count:
        parts.append(f"转发{video.share_count}")
    if video.collect_count:
        parts.append(f"收藏{video.collect_count}")
    if video.play_count:
        parts.append(f"播放{video.play_count}")
    return " / ".join(parts) if parts else "暂无数据"


def _clamp(value, low=0, high=100) -> float:
    """Clamp a value between low and high."""
    try:
        return min(high, max(low, float(value)))
    except (TypeError, ValueError):
        return 0.0


def _empty_result() -> Dict:
    """Return an empty/default quality evaluation result."""
    return {
        "hook_power": 0.0,
        "hook_power_reason": "",
        "conversion_power": 0.0,
        "conversion_power_reason": "",
        "reuse_value": 0.0,
        "reuse_value_reason": "",
        "emotional_drive": 0.0,
        "emotional_drive_reason": "",
        "quality_score": 0.0,
        "overall_analysis": "",
    }
