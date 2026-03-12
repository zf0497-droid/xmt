"""Work quality evaluation service.

⚠️ DEPRECATED - 计划在Phase 1清理中移除
此服务使用LLM进行复杂的内容评估，将被简化的基于数据的评估系统替代。

当前依赖方：
- scheduler_service.py: _author_demand_match_job(), _periodic_refilter_job()

Batch-evaluates an author's videos using LLM with full (untruncated) comment data.
Uses dynamic packing to fit multiple videos into a single LLM call within token budget.
Persists results to Video, Comment, DiscoveredAuthor, and Recommendation tables.

Key design principles:
  - Comments are NEVER sampled or truncated
  - Videos are the atomic unit; a video's data is never split across calls
  - Already-classified comments (intent_category != '') are reused, not re-classified
  - Already-evaluated videos (quality_evaluated_at within cache window) are skipped
  - Results are persisted immediately after each LLM call
"""

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, update as sql_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.video import Video
from app.models.comment import Comment
from app.models.discovered_author import DiscoveredAuthor
from app.models.recommendation import Recommendation
from app.services.entity_ssot_service import upsert_video_ssot
from app.services.llm_service import chat_completion, ModelSlot
from app.utils.helpers import compute_weighted_engagement

logger = logging.getLogger(__name__)

LLM_EVAL_SEMAPHORE = asyncio.Semaphore(3)
LLM_RETRY_ATTEMPTS = 3
LLM_RETRY_BASE_DELAY = 2.0
EVAL_CACHE_DAYS = 7
TOKEN_BUDGET = 80_000
PROMPT_OVERHEAD_TOKENS = 3_000


# ---------------------------------------------------------------------------
# Token estimation
# ---------------------------------------------------------------------------

def estimate_tokens(text: str) -> int:
    """Rough token estimate: ~1.5 Chinese chars/token, ~4 Latin chars/token."""
    if not text:
        return 0
    cn = sum(1 for c in text if '\u4e00' <= c <= '\u9fff')
    other = len(text) - cn
    return int(cn / 1.5 + other / 4)


# ---------------------------------------------------------------------------
# Comment cleaning — filter author self-replies and deduplicate by user
# ---------------------------------------------------------------------------

def clean_comments(
    comments: List[Comment],
    author_sec_uid: str = "",
) -> List[Comment]:
    """Pre-process comments for evaluation accuracy.

    1. Remove the video author's own comments and replies
    2. Deduplicate by user_sec_uid (keep the first comment per user)
    3. Remove empty text
    """
    filtered: List[Comment] = []
    seen_users: set = set()

    for c in comments:
        if not c.text or not c.text.strip():
            continue
        if author_sec_uid and c.user_sec_uid == author_sec_uid:
            continue
        uid = c.user_sec_uid or c.user_nickname or c.comment_id
        if uid in seen_users:
            continue
        seen_users.add(uid)
        filtered.append(c)

    return filtered


# ---------------------------------------------------------------------------
# WorkUnit construction
# ---------------------------------------------------------------------------

def build_work_unit(
    video: Video,
    comments: List[Comment],
    transcript: str,
    author_sec_uid: str = "",
) -> Dict[str, Any]:
    """Build a single video's complete data block for LLM evaluation.

    Comments are cleaned first: author self-replies removed, deduplicated by user.
    """
    effective = clean_comments(comments, author_sec_uid)

    hashtags = re.findall(r"#(\S+)", video.desc or "")
    clean_desc = re.sub(r"#\S+", "", video.desc or "").strip()

    comment_lines = [c.text.strip() for c in effective]

    raw_total = len(comments)
    author_removed = sum(
        1 for c in comments
        if author_sec_uid and c.user_sec_uid == author_sec_uid and c.text and c.text.strip()
    )

    unit_text_parts = [
        f"标题: {clean_desc}",
        f"话题: {', '.join(hashtags)}" if hashtags else "",
        f"文案: {transcript}" if transcript else "",
        f"点赞:{video.digg_count} 评论:{video.comment_count} "
        f"分享:{video.share_count} 收藏:{video.collect_count}",
        f"评论区({len(comment_lines)}条有效用户评论，已排除作者自评{author_removed}条，原始{raw_total}条):",
        "\n".join(comment_lines),
    ]
    unit_text = "\n".join(p for p in unit_text_parts if p)

    new_comments = [c for c in effective if not c.intent_category]
    classified_comments = [c for c in effective if c.intent_category]

    return {
        "video": video,
        "comments": effective,
        "all_comments_raw": comments,
        "new_comments": new_comments,
        "classified_comments": classified_comments,
        "transcript": transcript,
        "unit_text": unit_text,
        "token_estimate": estimate_tokens(unit_text),
        "author_sec_uid": author_sec_uid,
    }


# ---------------------------------------------------------------------------
# Dynamic packing
# ---------------------------------------------------------------------------

def pack_work_units(
    units: List[Dict], budget: int = TOKEN_BUDGET,
) -> List[List[Dict]]:
    """Greedily pack WorkUnits into batches within token budget.

    Each batch becomes one LLM call. A single video that exceeds the budget
    gets its own dedicated batch (never truncated).
    """
    batches: List[List[Dict]] = []
    current_batch: List[Dict] = []
    current_tokens = PROMPT_OVERHEAD_TOKENS

    for unit in units:
        t = unit["token_estimate"]
        if current_batch and (current_tokens + t) > budget:
            batches.append(current_batch)
            current_batch = []
            current_tokens = PROMPT_OVERHEAD_TOKENS

        current_batch.append(unit)
        current_tokens += t

    if current_batch:
        batches.append(current_batch)

    return batches


# ---------------------------------------------------------------------------
# LLM prompt and call
# ---------------------------------------------------------------------------

def _build_eval_prompt(units: List[Dict], demand_context: str) -> str:
    """Build the unified evaluation prompt for a batch of videos."""
    video_blocks = []
    for i, u in enumerate(units, 1):
        video_blocks.append(f"=== 作品{i} ===\n{u['unit_text']}")

    videos_text = "\n\n".join(video_blocks)

    relevance_instruction = ""
    if demand_context:
        relevance_instruction = f"""
重要：你必须首先判断每个作品是否与以下用户需求相关：
{demand_context}

relevance规则：
- 如果作品内容（标题、文案、话题）与用户需求的行业/产品/服务明显无关，relevance必须为false，content_score直接给0-2分
- 例如：用户需求是"家装获客"，但作品内容是育儿/美食/旅游等无关领域，则relevance=false
- 只有作品内容确实涉及用户需求的行业领域时，relevance才为true"""

    return f"""你是一位短视频内容分析专家。请对以下{len(units)}个作品逐一分析，返回JSON数组。
{relevance_instruction}

对每个作品完成以下判定：
1. relevance: 是否与用户需求行业相关（true/false）
2. content_type: 内容类型（marketing=营销转化类 / ip_building=IP打造类 / traffic=流量引爆类）
3. content_score: 内容质量分（0-10），评分标准：
   - 如果relevance=false，分数不得超过2分
   - marketing: 文案吸引力（是否能引发用户咨询/购买意向）
   - ip_building: 内容专业度（是否体现领域专业性和个人品牌）
   - traffic: 选题钩子力（标题/话题是否能引发好奇和传播）
4. quality_reason: 一句话评价理由（30字内）
5. comment_intents: 对评论区每条评论分类意向，格式为数组：
   - action: 转化行动型——仅限明确表达购买/咨询/合作意愿的评论，例如：问价格、要联系方式、想定制、想参观、怎么下单、多少钱。注意：仅仅说"不错"、"靠谱"、"专业"不算action，必须有明确的购买/咨询行为意图
   - trust: 信任背书型——已使用过该产品/服务并给出正面反馈的评论，例如：已在这家做过、质量确实好、用了两年了。注意：一般性的夸赞如"老板大气"、"真不错"不算trust，必须体现真实使用经历
   - recognition: 认同型——对观点或内容表示认同，例如：说得对、太真实了、确实是这样、支持
   - learning: 学习型——表示学到了知识或收藏，例如：学到了、收藏了、干货、记笔记
   - neutral: 中性型——无明确态度，例如：666、表情符号、段子、无意义回复
   - negative: 负面型——质疑、批评或认为是广告，例如：广告、骗子、割韭菜、不靠谱

⚠️ 分类严格要求：
- action必须极其严格：只有用户明确表达了"想买/想做/想咨询/想了解价格/想联系"等转化意图才算action。感叹好、点赞夸赞、表示认同都不算。
- 攻略/避坑/科普类内容下的"确实是这样"、"太对了"是recognition而非action
- 吐槽行业乱象的评论是recognition或negative，不是action
- "可以参观一下吗？"、"怎么联系？"、"多少钱？"才是真正的action

注意：评论区数据已经过预处理，作者自身的置顶评论和回复已被排除，同一用户多条评论已去重，因此以下均为真实独立用户的有效评论。请基于这些有效评论进行意向分类和质量评判。
如果有效评论数为0或极少，请在评分时体现这一点——缺乏用户互动验证的内容不应获得高效果分。

{videos_text}

严格返回JSON数组（不要markdown代码块），每个元素格式：
[{{
  "video_idx": 1,
  "relevance": true,
  "content_type": "marketing",
  "content_score": 7.5,
  "quality_reason": "文案精准切中用户痛点，评论区咨询意愿强",
  "comment_intents": ["action","neutral","trust","neutral","learning",...]
}}]

comment_intents数组长度必须与该作品评论区条数一致，按评论顺序逐一对应。"""


LLM_CALL_TIMEOUT = 120  # seconds per single LLM call

async def _call_llm_with_retry(prompt: str, max_tokens: int = 8192) -> str:
    for attempt in range(1, LLM_RETRY_ATTEMPTS + 1):
        try:
            async with LLM_EVAL_SEMAPHORE:
                result = await asyncio.wait_for(
                    chat_completion(
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.1,
                        max_tokens=max_tokens,
                        task_type="content_quality_eval",
                    ),
                    timeout=LLM_CALL_TIMEOUT,
                )
                return result
        except asyncio.TimeoutError:
            logger.warning(f"LLM eval attempt {attempt} timed out ({LLM_CALL_TIMEOUT}s)")
            if attempt == LLM_RETRY_ATTEMPTS:
                raise RuntimeError(f"LLM call timed out after {LLM_RETRY_ATTEMPTS} attempts")
            await asyncio.sleep(LLM_RETRY_BASE_DELAY)
        except Exception as e:
            if attempt == LLM_RETRY_ATTEMPTS:
                raise
            delay = LLM_RETRY_BASE_DELAY * (2 ** (attempt - 1))
            logger.warning(
                f"LLM eval attempt {attempt} failed: {e}, "
                f"retrying in {delay:.0f}s"
            )
            await asyncio.sleep(delay)
    return ""


def _parse_llm_response(text: str) -> List[Dict]:
    """Parse LLM JSON response, handling possible markdown fences."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r'\[.*\]', cleaned, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    logger.error(f"Failed to parse LLM response: {cleaned[:200]}")
    return []


# ---------------------------------------------------------------------------
# Effect metric computation (data-driven, no LLM)
# ---------------------------------------------------------------------------

INTENT_WEIGHTS = {
    "action": 5.0, "trust": 3.0, "learning": 2.0,
    "recognition": 1.5, "neutral": 0.3, "negative": -1.0,
}
MARKETING_INTENT_TYPES = {"action"}


def compute_effect_metric(
    video: Video, comments: List[Comment], content_type: str,
    author_sec_uid: str = "",
) -> Tuple[float, str]:
    """Compute the type-specific effect metric from comment intents and interaction data.

    For intent-based metrics (marketing), only cleaned comments (author-excluded,
    deduplicated) are considered.
    """
    effective = clean_comments(comments, author_sec_uid) if author_sec_uid else comments

    if content_type == "marketing":
        intent_count = sum(
            1 for c in effective
            if c.intent_category in MARKETING_INTENT_TYPES
        )
        total = max(len(effective), 1)
        return round(intent_count / total, 4), "获客效率"

    elif content_type == "ip_building":
        stickiness = (
            (video.comment_count or 0) + (video.collect_count or 0) + (video.share_count or 0)
        ) / max(video.digg_count or 1, 1)
        return round(stickiness, 4), "粉丝粘性"

    else:  # traffic
        engagement = compute_weighted_engagement(
            video.digg_count or 0, video.comment_count or 0,
            video.share_count or 0, video.collect_count or 0,
        )
        return round(engagement, 2), "传播效率"


def is_quality_work(
    content_score: float,
    effect_metric: float,
    content_type: str,
    baselines: Dict[str, float],
) -> bool:
    """Check if a video meets quality thresholds on both dimensions."""
    quality_baseline = baselines.get("content_quality_baseline", 6.0)
    if content_score < quality_baseline:
        return False

    if content_type == "marketing":
        return effect_metric >= baselines.get("marketing_intent_baseline", 0.05)
    elif content_type == "ip_building":
        return effect_metric >= baselines.get("ip_stickiness_baseline", 0.1)
    else:
        return effect_metric >= baselines.get("traffic_engagement_baseline", 5000.0)


# ---------------------------------------------------------------------------
# Persistence helpers
# ---------------------------------------------------------------------------

async def _persist_comment_intents(
    db: AsyncSession, comments: List[Comment], intents: List[str],
) -> int:
    """Write LLM-classified intents back to Comment rows. Returns count updated."""
    now = datetime.utcnow()
    updated = 0
    for comment, intent in zip(comments, intents):
        if intent and intent in INTENT_WEIGHTS:
            await db.execute(
                sql_update(Comment)
                .where(Comment.id == comment.id)
                .values(
                    intent_category=intent,
                    intent_confidence=0.85,
                    intent_classified_at=now,
                )
            )
            updated += 1
    return updated


async def _persist_video_evaluation(
    db: AsyncSession, video: Video,
    content_type: str, content_score: float,
    effect_val: float, effect_name: str,
    quality: bool, reason: str,
) -> None:
    """Write evaluation results to Video row."""
    await upsert_video_ssot(
        db,
        aweme_id=video.aweme_id,
        author_id=video.author_id,
        content_type_label=content_type,
        content_score=content_score,
        effect_metric=effect_val,
        effect_metric_name=effect_name,
        is_quality_work=quality,
        quality_reason=reason,
        quality_evaluated_at=datetime.utcnow(),
        evaluation_status="evaluated",
    )


async def _persist_author_stats(
    db: AsyncSession, author: DiscoveredAuthor,
    evaluated_videos: List[Dict],
) -> None:
    """Update author aggregate quality metrics."""
    if not evaluated_videos:
        return

    quality_count = sum(1 for v in evaluated_videos if v["is_quality"])
    total = len(evaluated_videos)
    avg_score = sum(v["content_score"] for v in evaluated_videos) / total
    avg_effect = sum(v["effect_metric"] for v in evaluated_videos) / total

    # Determine primary content type by majority
    type_counts: Dict[str, int] = {}
    for v in evaluated_videos:
        ct = v["content_type"]
        type_counts[ct] = type_counts.get(ct, 0) + 1
    primary_type = max(type_counts, key=type_counts.get) if type_counts else ""

    await db.execute(
        sql_update(DiscoveredAuthor)
        .where(DiscoveredAuthor.id == author.id)
        .values(
            quality_work_count=quality_count,
            quality_work_ratio=round(quality_count / max(total, 1), 3),
            avg_content_score=round(avg_score, 2),
            avg_effect_metric=round(avg_effect, 4),
            content_type_primary=primary_type,
            quality_evaluated_at=datetime.utcnow(),
        )
    )


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def batch_evaluate_works(
    db: AsyncSession,
    author: DiscoveredAuthor,
    videos: List[Video],
    demand_profile: Optional[Any] = None,
    *,
    force: bool = False,
) -> Dict[str, Any]:
    """Evaluate all videos for an author using batch LLM calls.

    Respects caches: already-evaluated videos are skipped (unless force=True),
    already-classified comments are reused.

    Returns summary dict with evaluation results.
    """
    if not videos:
        return {"evaluated": 0, "skipped": 0, "quality_count": 0}

    baselines = {}
    demand_context = ""
    if demand_profile:
        baselines = {
            "content_quality_baseline": getattr(demand_profile, "content_quality_baseline", 6.0) or 6.0,
            "marketing_intent_baseline": getattr(demand_profile, "marketing_intent_baseline", 0.05) or 0.05,
            "ip_stickiness_baseline": getattr(demand_profile, "ip_stickiness_baseline", 0.1) or 0.1,
            "traffic_engagement_baseline": getattr(demand_profile, "traffic_engagement_baseline", 5000.0) or 5000.0,
        }
        goal = getattr(demand_profile, "goal_type", "") or ""
        keywords = getattr(demand_profile, "goal_keywords", "[]") or "[]"
        profile_name = getattr(demand_profile, "name", "") or ""
        profile_desc = getattr(demand_profile, "description", "") or ""
        neg_keywords = getattr(demand_profile, "negative_keywords", "[]") or "[]"
        parts = []
        if profile_name:
            parts.append(f"需求名称: {profile_name}")
        if profile_desc:
            parts.append(f"需求描述: {profile_desc}")
        if goal:
            parts.append(f"目标类型: {goal}")
        if keywords and keywords != "[]":
            parts.append(f"行业关键词: {keywords}")
        if neg_keywords and neg_keywords != "[]":
            parts.append(f"排除关键词: {neg_keywords}")
        if parts:
            demand_context = "\n".join(parts)

    cache_cutoff = datetime.utcnow() - timedelta(days=EVAL_CACHE_DAYS)
    evaluated_results: List[Dict] = []
    units_to_eval: List[Dict] = []
    skipped = 0

    for video in videos:
        # Cache check: skip if recently evaluated and no significant new comments
        if not force and video.quality_evaluated_at and video.quality_evaluated_at > cache_cutoff:
            new_comments_result = await db.execute(
                select(Comment).where(
                    Comment.video_id == video.id,
                    Comment.intent_category == "",
                )
            )
            new_comment_count = len(list(new_comments_result.scalars()))
            total_result = await db.execute(
                select(Comment).where(Comment.video_id == video.id)
            )
            total_count = len(list(total_result.scalars()))

            # Skip if <10% new comments relative to total
            if total_count > 0 and new_comment_count / total_count < 0.1:
                evaluated_results.append({
                    "video_id": video.id,
                    "content_type": video.content_type_label or "",
                    "content_score": video.content_score or 0,
                    "effect_metric": video.effect_metric or 0,
                    "is_quality": video.is_quality_work or False,
                })
                skipped += 1
                continue

        # Load all comments for this video
        comments_result = await db.execute(
            select(Comment)
            .where(Comment.video_id == video.id)
            .order_by(Comment.create_time.asc())
        )
        all_comments = list(comments_result.scalars())

        transcript = video.transcript or ""
        unit = build_work_unit(video, all_comments, transcript, author_sec_uid=author.sec_uid)
        units_to_eval.append(unit)

    if not units_to_eval:
        await _persist_author_stats(db, author, evaluated_results)
        await db.flush()
        return {"evaluated": 0, "skipped": skipped, "quality_count": sum(1 for r in evaluated_results if r["is_quality"])}

    # Dynamic packing
    batches = pack_work_units(units_to_eval)
    logger.info(
        f"Evaluating {len(units_to_eval)} videos for author {author.nickname} "
        f"in {len(batches)} LLM call(s)"
    )

    for batch_idx, batch in enumerate(batches):
        prompt = _build_eval_prompt(batch, demand_context)

        try:
            raw_response = await _call_llm_with_retry(prompt)
            parsed = _parse_llm_response(raw_response)
        except Exception as e:
            logger.error(f"LLM eval failed for batch {batch_idx}: {e}")
            for unit in batch:
                failed_video = unit["video"]
                await upsert_video_ssot(
                    db,
                    aweme_id=failed_video.aweme_id,
                    author_id=failed_video.author_id,
                    evaluation_status="failed",
                )
            continue

        # Process each video's result
        for unit in batch:
            video = unit["video"]
            comments = unit["comments"]
            new_comments = unit["new_comments"]

            # Find matching result from LLM response
            video_idx = batch.index(unit) + 1
            result_item = None
            for item in parsed:
                if item.get("video_idx") == video_idx:
                    result_item = item
                    break

            if not result_item:
                logger.warning(f"No LLM result for video_idx={video_idx}, video={video.aweme_id}")
                await upsert_video_ssot(
                    db,
                    aweme_id=video.aweme_id,
                    author_id=video.author_id,
                    evaluation_status="failed",
                )
                continue

            relevance = result_item.get("relevance", True)
            content_type = result_item.get("content_type", "traffic")
            content_score = float(result_item.get("content_score", 0))
            quality_reason = result_item.get("quality_reason", "")

            if relevance is False or relevance == "false":
                content_score = min(content_score, 2.0)
                if not quality_reason:
                    quality_reason = "内容与需求行业不相关"

            # Persist comment intents from LLM to all unclassified comments
            llm_intents = result_item.get("comment_intents", [])
            if llm_intents:
                intents_to_persist = []
                comments_to_persist = []
                for idx, comment in enumerate(comments):
                    if idx < len(llm_intents) and not comment.intent_category:
                        intents_to_persist.append(llm_intents[idx])
                        comments_to_persist.append(comment)
                if comments_to_persist:
                    await _persist_comment_intents(db, comments_to_persist, intents_to_persist)

            # Refresh intent data on comment objects for metric computation
            for idx, comment in enumerate(comments):
                if idx < len(llm_intents) and not comment.intent_category:
                    comment.intent_category = llm_intents[idx] if idx < len(llm_intents) else "neutral"

            a_sec_uid = unit.get("author_sec_uid", "")
            effect_val, effect_name = compute_effect_metric(video, comments, content_type, author_sec_uid=a_sec_uid)
            quality = is_quality_work(content_score, effect_val, content_type, baselines)

            await _persist_video_evaluation(
                db, video, content_type, content_score,
                effect_val, effect_name, quality, quality_reason,
            )

            evaluated_results.append({
                "video_id": video.id,
                "content_type": content_type,
                "content_score": content_score,
                "effect_metric": effect_val,
                "is_quality": quality,
            })

        await db.flush()

    # Update author stats
    await _persist_author_stats(db, author, evaluated_results)
    await db.flush()

    quality_count = sum(1 for r in evaluated_results if r["is_quality"])
    logger.info(
        f"Author {author.nickname}: evaluated={len(units_to_eval)}, "
        f"skipped={skipped}, quality={quality_count}/{len(evaluated_results)}"
    )

    return {
        "evaluated": len(units_to_eval),
        "skipped": skipped,
        "quality_count": quality_count,
        "results": evaluated_results,
    }
