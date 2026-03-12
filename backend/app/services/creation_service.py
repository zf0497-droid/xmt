"""Creation service — four-mode AI content creation engine (Phase 2).

Modes:
  A. rewrite     — Adapt a single viral video for the enterprise
  B. template    — Extract template from multiple virals, generate variants
  C. original    — Generate original content from topic + framework
  D. auto_learn  — Learn from benchmark accounts, batch-generate scripts
"""

import json
import logging
import time
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.video import Video
from app.models.author import Author
from app.models.creation import CreationRecord
from app.models.prompt_template import PromptTemplate
from app.services.llm_service import chat_completion, ModelSlot
from app.services.company_service import get_profile_context, get_profile_snapshot
from app.services.content_analysis_service import (
    _build_metrics_summary,
    _build_author_info,
    _get_prompt_template,
    _render_template,
)
from app.utils.helpers import format_count

logger = logging.getLogger(__name__)

FRAMEWORK_NAMES = {
    "3t": "3T黄金公式", "pain_solution": "痛点-方案式", "fab": "FAB产品式",
    "inverted_pyramid": "倒金字塔式", "story_arc": "故事弧线式",
    "hook_loop": "钩子循环式", "aida": "AIDA经典式", "suspense_reversal": "悬念反转式",
}


# ═══════════════════════════════════════════════════════════════════════════
# Shared Helpers
# ═══════════════════════════════════════════════════════════════════════════

def _safe_parse_json(text: str) -> dict:
    """Try to extract and parse JSON from LLM response."""
    # Try direct parse first
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Try to extract JSON block from markdown
    for marker in ("```json", "```"):
        if marker in text:
            start = text.index(marker) + len(marker)
            end = text.index("```", start) if "```" in text[start:] else len(text)
            try:
                return json.loads(text[start:end].strip())
            except json.JSONDecodeError:
                pass
    # Return as raw content
    return {"content_raw": text}


async def _load_videos(db: AsyncSession, video_ids: list[int]) -> list[Video]:
    """Load videos by IDs."""
    if not video_ids:
        return []
    result = await db.execute(select(Video).where(Video.id.in_(video_ids)))
    return list(result.scalars().all())


async def _load_author(db: AsyncSession, author_id: int) -> Optional[Author]:
    """Load an author by ID."""
    result = await db.execute(select(Author).where(Author.id == author_id))
    return result.scalar_one_or_none()


def _build_video_content_block(videos: list[Video], max_per_video: int = 600) -> str:
    """Build a content summary block from a list of videos."""
    parts = []
    for i, v in enumerate(videos, 1):
        transcript = (v.transcript or v.desc or "无文案")[:max_per_video]
        parts.append(
            f"\n--- 视频{i} (爆款分: {v.viral_score:.0f}, {v.viral_level}) ---\n"
            f"标题: {v.desc or '无'}\n"
            f"数据: {_build_metrics_summary(v)}\n"
            f"文案: {transcript}\n"
        )
    return "".join(parts)


def _clip_text(text: str, limit: int) -> str:
    return (text or "")[:limit]


def _compute_generation_tokens(
    target_word_count: int,
    *,
    default_tokens: int = 1800,
    min_tokens: int = 900,
    max_tokens: int = 3200,
) -> int:
    """Estimate a tighter token budget to reduce latency."""
    if target_word_count and target_word_count > 0:
        estimated = int(target_word_count * 2.2) + 500
        return max(min_tokens, min(max_tokens, estimated))
    return max(min_tokens, min(max_tokens, default_tokens))


async def _save_record(
    db: AsyncSession,
    mode: str,
    parsed: dict,
    *,
    source_video_ids: list[int] = None,
    source_author_ids: list[int] = None,
    instruction: str = "",
    company_snapshot: str = "",
    parent_id: int = None,
    parent_version: int = 0,
    llm_model: str = "",
    generation_time_ms: int = 0,
) -> CreationRecord:
    """Persist a creation result to the database."""
    # Handle both single-script and multi-variant outputs
    scripts = parsed.get("variants") or parsed.get("scripts")
    if scripts and isinstance(scripts, list) and len(scripts) > 0:
        # For template/auto_learn mode, save the first variant as primary
        primary = scripts[0]
    else:
        primary = parsed

    record = CreationRecord(
        mode=mode,
        framework_type=primary.get("framework") or primary.get("template_framework", ""),
        title=primary.get("title", ""),
        hook=primary.get("hook", ""),
        body_json=json.dumps(primary.get("body", []), ensure_ascii=False),
        cta=primary.get("cta", ""),
        content_raw=json.dumps(parsed, ensure_ascii=False),
        hashtags=json.dumps(primary.get("hashtags", []), ensure_ascii=False),
        seo_keywords=json.dumps(primary.get("seo_keywords", []), ensure_ascii=False),
        duration_estimate=primary.get("duration_estimate", 0),
        source_video_ids=json.dumps(source_video_ids or [], ensure_ascii=False),
        source_author_ids=json.dumps(source_author_ids or [], ensure_ascii=False),
        instruction=instruction,
        company_profile_snapshot=company_snapshot,
        version=(parent_version + 1) if parent_id else 1,
        parent_id=parent_id,
        status="draft",
        llm_model=llm_model,
        generation_time_ms=generation_time_ms,
    )
    db.add(record)
    await db.flush()
    return record


# ═══════════════════════════════════════════════════════════════════════════
# Mode A: Rewrite (爆款改写)
# ═══════════════════════════════════════════════════════════════════════════

async def rewrite_content(
    db: AsyncSession,
    video_id: int,
    custom_instruction: str = "",
    parent_id: int = None,
    target_word_count: int = 0,
) -> dict:
    """Rewrite/adapt a viral video using the enhanced creation_rewrite template."""
    videos = await _load_videos(db, [video_id])
    if not videos:
        raise ValueError("视频不存在")
    video = videos[0]

    transcript = _clip_text(video.transcript or "", 1800)
    if not transcript.strip():
        # Auto-extract transcript on demand to avoid manual pre-step in workbench flow.
        try:
            # For search-imported videos, first resolve a fresh playable URL by
            # walking the author's post list (same reliable path as author detail).
            from app.services.video_service import ensure_fresh_video_url
            from app.services.subtitle_service import extract_transcript
            await ensure_fresh_video_url(db, video, force=True)
            extracted = await extract_transcript(
                db,
                video,
                getattr(video, "author_nickname", "") or "",
                force=False,
            )
            transcript = _clip_text((extracted or {}).get("transcript") or video.transcript or "", 1800)
        except Exception as e:
            logger.warning(f"rewrite_content auto transcript extraction failed for video {video_id}: {e}")

    if not transcript.strip():
        raise ValueError("该视频原文提取失败，已中断创作，请稍后重试")

    # Load company context
    company_ctx = await get_profile_context(db)
    company_snapshot = await get_profile_snapshot(db)

    # Try enhanced template first, fallback to legacy
    tpl = await _get_prompt_template(db, "creation_rewrite")
    if not tpl:
        tpl = await _get_prompt_template(db, "content_rewrite")
    if not tpl:
        raise ValueError("改写提示词模板未配置")

    # Load framework info if available
    from app.models.content_analysis import ContentAnalysis
    ca_result = await db.execute(
        select(ContentAnalysis).where(ContentAnalysis.video_id == video_id).limit(1)
    )
    ca = ca_result.scalar_one_or_none()
    framework_info = ""
    if ca and ca.framework_type:
        framework_info = f"框架类型: {FRAMEWORK_NAMES.get(ca.framework_type, ca.framework_type)}\n"
        if ca.framework_analysis:
            try:
                fw_data = json.loads(ca.framework_analysis)
                framework_info += json.dumps(fw_data, ensure_ascii=False, indent=2)
            except Exception:
                framework_info += ca.framework_analysis

    word_hint = f"\n【目标字数】请生成约 {target_word_count} 字的文案。" if target_word_count > 0 else ""

    variables = {
        "company_context": company_ctx or "（未配置企业画像，请在设置中填写）",
        "video_transcript": transcript,
        "video_desc": video.desc or "无",
        "metrics_summary": _build_metrics_summary(video),
        "framework_info": framework_info or "（未进行框架拆解）",
        "custom_instruction": f"\n【额外要求】\n{custom_instruction}" if custom_instruction else "",
    }

    messages = [
        {"role": "system", "content": tpl.system_prompt},
        {"role": "user", "content": _render_template(tpl.user_prompt_template, variables) + word_hint},
    ]

    t0 = time.time()
    raw = await chat_completion(
        messages,
        slot=ModelSlot.FAST,
        max_tokens=_compute_generation_tokens(target_word_count, default_tokens=1600, max_tokens=2800),
        temperature=0.6,
    )
    elapsed = int((time.time() - t0) * 1000)

    parsed = _safe_parse_json(raw)

    # Get parent version
    parent_version = 0
    if parent_id:
        pr = await db.execute(select(CreationRecord).where(CreationRecord.id == parent_id))
        parent_rec = pr.scalar_one_or_none()
        if parent_rec:
            parent_version = parent_rec.version

    record = await _save_record(
        db, "rewrite", parsed,
        source_video_ids=[video_id],
        instruction=custom_instruction,
        company_snapshot=company_snapshot,
        parent_id=parent_id,
        parent_version=parent_version,
        generation_time_ms=elapsed,
    )

    return {"record_id": record.id, "data": parsed, "generation_time_ms": elapsed}


# ═══════════════════════════════════════════════════════════════════════════
# Mode A2: Rewrite from Text (纯文本改写)
# ═══════════════════════════════════════════════════════════════════════════

async def rewrite_from_text(
    db: AsyncSession,
    raw_text: str,
    custom_instruction: str = "",
    parent_id: int = None,
    target_word_count: int = 0,
) -> dict:
    """Rewrite/adapt from pasted raw text (no video_id needed).

    This enables pasting competitor copy, external inspiration, or any raw script
    and generating an enterprise-adapted version.
    """
    if not raw_text.strip():
        raise ValueError("请输入要改写的原始文案")

    company_ctx = await get_profile_context(db)
    company_snapshot = await get_profile_snapshot(db)

    tpl = await _get_prompt_template(db, "creation_rewrite")
    if not tpl:
        tpl = await _get_prompt_template(db, "content_rewrite")
    if not tpl:
        raise ValueError("改写提示词模板未配置")

    word_hint = f"\n【目标字数】请生成约 {target_word_count} 字的文案。" if target_word_count > 0 else ""

    variables = {
        "company_context": company_ctx or "（未配置企业画像，请在设置中填写）",
        "video_transcript": _clip_text(raw_text, 2200),
        "video_desc": raw_text[:80],
        "metrics_summary": "（粘贴文案，无原始数据）",
        "framework_info": "（粘贴文案，请自动识别最适合的框架）",
        "custom_instruction": f"\n【额外要求】\n{custom_instruction}" if custom_instruction else "",
    }

    messages = [
        {"role": "system", "content": tpl.system_prompt},
        {"role": "user", "content": _render_template(tpl.user_prompt_template, variables) + word_hint},
    ]

    t0 = time.time()
    raw = await chat_completion(
        messages,
        slot=ModelSlot.FAST,
        max_tokens=_compute_generation_tokens(target_word_count, default_tokens=1600, max_tokens=2800),
        temperature=0.6,
    )
    elapsed = int((time.time() - t0) * 1000)

    parsed = _safe_parse_json(raw)

    parent_version = 0
    if parent_id:
        pr = await db.execute(select(CreationRecord).where(CreationRecord.id == parent_id))
        parent_rec = pr.scalar_one_or_none()
        if parent_rec:
            parent_version = parent_rec.version

    record = await _save_record(
        db, "rewrite", parsed,
        instruction=custom_instruction,
        company_snapshot=company_snapshot,
        parent_id=parent_id,
        parent_version=parent_version,
        generation_time_ms=elapsed,
    )

    return {"record_id": record.id, "data": parsed, "generation_time_ms": elapsed}


# ═══════════════════════════════════════════════════════════════════════════
# Mode B: Template (模板创作)
# ═══════════════════════════════════════════════════════════════════════════

async def create_from_template(
    db: AsyncSession,
    video_ids: list[int],
    custom_instruction: str = "",
    parent_id: int = None,
    target_word_count: int = 0,
) -> dict:
    """Extract template from multiple viral videos and generate variants."""
    videos = await _load_videos(db, video_ids)
    if not videos:
        raise ValueError("未找到指定的视频")
    if len(videos) < 2:
        raise ValueError("模板创作至少需要2条参考视频")

    company_ctx = await get_profile_context(db)
    company_snapshot = await get_profile_snapshot(db)

    tpl = await _get_prompt_template(db, "creation_template")
    if not tpl:
        raise ValueError("模板创作提示词未配置")

    viral_content = _build_video_content_block(videos)

    word_hint = f"\n【目标字数】请生成约 {target_word_count} 字的文案。" if target_word_count > 0 else ""

    variables = {
        "company_context": company_ctx or "（未配置企业画像，请在设置中填写）",
        "viral_videos_content": viral_content,
        "custom_instruction": f"\n【额外要求】\n{custom_instruction}" if custom_instruction else "",
    }

    messages = [
        {"role": "system", "content": tpl.system_prompt},
        {"role": "user", "content": _render_template(tpl.user_prompt_template, variables) + word_hint},
    ]

    t0 = time.time()
    raw = await chat_completion(
        messages,
        slot=ModelSlot.FAST,
        max_tokens=_compute_generation_tokens(target_word_count, default_tokens=2200, max_tokens=3400),
        temperature=0.6,
    )
    elapsed = int((time.time() - t0) * 1000)

    parsed = _safe_parse_json(raw)

    parent_version = 0
    if parent_id:
        pr = await db.execute(select(CreationRecord).where(CreationRecord.id == parent_id))
        parent_rec = pr.scalar_one_or_none()
        if parent_rec:
            parent_version = parent_rec.version

    record = await _save_record(
        db, "template", parsed,
        source_video_ids=[v.id for v in videos],
        instruction=custom_instruction,
        company_snapshot=company_snapshot,
        parent_id=parent_id,
        parent_version=parent_version,
        generation_time_ms=elapsed,
    )

    return {"record_id": record.id, "data": parsed, "generation_time_ms": elapsed}


# ═══════════════════════════════════════════════════════════════════════════
# Mode C: Original (原创生成)
# ═══════════════════════════════════════════════════════════════════════════

async def create_original(
    db: AsyncSession,
    topic_direction: str,
    framework_type: str = "",
    custom_instruction: str = "",
    parent_id: int = None,
    target_word_count: int = 0,
) -> dict:
    """Generate original content from topic direction + framework type."""
    if not topic_direction.strip():
        raise ValueError("请输入选题方向")

    company_ctx = await get_profile_context(db)
    company_snapshot = await get_profile_snapshot(db)

    tpl = await _get_prompt_template(db, "creation_original")
    if not tpl:
        raise ValueError("原创生成提示词未配置")

    # Build framework hint
    fw_hint = ""
    if framework_type and framework_type in FRAMEWORK_NAMES:
        fw_hint = f"{framework_type} ({FRAMEWORK_NAMES[framework_type]})"
    else:
        fw_hint = "自动选择最合适的框架"

    # Load recent viral patterns as reference (top 5 viral videos from DB)
    vr = await db.execute(
        select(Video)
        .where(Video.viral_score > 60)
        .order_by(Video.viral_score.desc())
        .limit(3)
    )
    top_virals = list(vr.scalars().all())
    viral_patterns = ""
    if top_virals:
        viral_patterns = "系统中评分最高的爆款参考：\n"
        for v in top_virals:
            viral_patterns += f"- {v.desc or '无标题'} (分数{v.viral_score:.0f}, {v.viral_level})\n"

    word_hint = f"\n【目标字数】请生成约 {target_word_count} 字的文案。" if target_word_count > 0 else ""

    variables = {
        "company_context": company_ctx or "（未配置企业画像，请在设置中填写）",
        "topic_direction": topic_direction,
        "framework_type": fw_hint,
        "viral_patterns": viral_patterns or "（暂无爆款数据参考）",
        "custom_instruction": f"\n【额外要求】\n{custom_instruction}" if custom_instruction else "",
    }

    messages = [
        {"role": "system", "content": tpl.system_prompt},
        {"role": "user", "content": _render_template(tpl.user_prompt_template, variables) + word_hint},
    ]

    t0 = time.time()
    raw = await chat_completion(
        messages,
        slot=ModelSlot.FAST,
        max_tokens=_compute_generation_tokens(target_word_count, default_tokens=1700, max_tokens=3000),
        temperature=0.6,
    )
    elapsed = int((time.time() - t0) * 1000)

    parsed = _safe_parse_json(raw)

    parent_version = 0
    if parent_id:
        pr = await db.execute(select(CreationRecord).where(CreationRecord.id == parent_id))
        parent_rec = pr.scalar_one_or_none()
        if parent_rec:
            parent_version = parent_rec.version

    record = await _save_record(
        db, "original", parsed,
        instruction=custom_instruction,
        company_snapshot=company_snapshot,
        parent_id=parent_id,
        parent_version=parent_version,
        generation_time_ms=elapsed,
    )

    return {"record_id": record.id, "data": parsed, "generation_time_ms": elapsed}


# ═══════════════════════════════════════════════════════════════════════════
# Mode D: Auto Learn (自动学习创作)
# ═══════════════════════════════════════════════════════════════════════════

async def auto_learn_create(
    db: AsyncSession,
    author_ids: list[int],
    custom_instruction: str = "",
    parent_id: int = None,
    target_word_count: int = 0,
) -> dict:
    """Learn from benchmark accounts and generate a batch of scripts."""
    if not author_ids:
        raise ValueError("请选择至少一个对标账号")

    company_ctx = await get_profile_context(db)
    company_snapshot = await get_profile_snapshot(db)

    tpl = await _get_prompt_template(db, "creation_auto_learn")
    if not tpl:
        raise ValueError("自动学习创作提示词未配置")

    # Load authors and their top videos
    benchmark_author_info = ""
    benchmark_videos_content = ""

    for aid in author_ids[:3]:  # Limit to 3 authors for faster first response
        author = await _load_author(db, aid)
        if not author:
            continue
        benchmark_author_info += f"\n--- 对标账号: @{author.nickname} ---\n"
        benchmark_author_info += _build_author_info(author) + "\n"

        # Load top viral videos from this author
        vr = await db.execute(
            select(Video)
            .where(Video.author_id == aid, Video.viral_score > 0)
            .order_by(Video.viral_score.desc())
            .limit(5)
        )
        author_videos = list(vr.scalars().all())
        if author_videos:
            benchmark_videos_content += f"\n=== @{author.nickname} 的爆款视频 ===\n"
            benchmark_videos_content += _build_video_content_block(author_videos, max_per_video=240)

    if not benchmark_author_info:
        raise ValueError("未找到指定的对标账号")

    word_hint = f"\n【目标字数】每条脚本请生成约 {target_word_count} 字的文案。" if target_word_count > 0 else ""

    variables = {
        "company_context": company_ctx or "（未配置企业画像，请在设置中填写）",
        "benchmark_videos_content": benchmark_videos_content or "（暂无视频数据）",
        "benchmark_author_info": benchmark_author_info,
        "custom_instruction": f"\n【额外要求】\n{custom_instruction}" if custom_instruction else "",
    }

    messages = [
        {"role": "system", "content": tpl.system_prompt},
        {"role": "user", "content": _render_template(tpl.user_prompt_template, variables) + word_hint},
    ]

    t0 = time.time()
    raw = await chat_completion(
        messages,
        slot=ModelSlot.FAST,
        max_tokens=_compute_generation_tokens(target_word_count, default_tokens=2600, max_tokens=4200),
        temperature=0.6,
    )
    elapsed = int((time.time() - t0) * 1000)

    parsed = _safe_parse_json(raw)

    parent_version = 0
    if parent_id:
        pr = await db.execute(select(CreationRecord).where(CreationRecord.id == parent_id))
        parent_rec = pr.scalar_one_or_none()
        if parent_rec:
            parent_version = parent_rec.version

    record = await _save_record(
        db, "auto_learn", parsed,
        source_author_ids=author_ids,
        instruction=custom_instruction,
        company_snapshot=company_snapshot,
        parent_id=parent_id,
        parent_version=parent_version,
        generation_time_ms=elapsed,
    )

    return {"record_id": record.id, "data": parsed, "generation_time_ms": elapsed}


# ═══════════════════════════════════════════════════════════════════════════
# Recreate (重新创作 — all modes)
# ═══════════════════════════════════════════════════════════════════════════

async def recreate(
    db: AsyncSession,
    record_id: int,
    additional_instruction: str = "",
) -> dict:
    """Recreate from an existing record with optional additional instructions."""
    result = await db.execute(
        select(CreationRecord).where(CreationRecord.id == record_id)
    )
    record = result.scalar_one_or_none()
    if not record:
        raise ValueError("创作记录不存在")

    mode = record.mode
    instruction = record.instruction
    if additional_instruction:
        instruction = f"{instruction}\n{additional_instruction}" if instruction else additional_instruction

    # Parse source IDs
    try:
        video_ids = json.loads(record.source_video_ids) if record.source_video_ids else []
    except Exception:
        video_ids = []
    try:
        author_ids = json.loads(record.source_author_ids) if record.source_author_ids else []
    except Exception:
        author_ids = []

    if mode == "rewrite":
        vid = video_ids[0] if video_ids else 0
        if not vid:
            raise ValueError("原始视频已丢失，无法重新创作")
        return await rewrite_content(db, vid, instruction, parent_id=record_id)

    elif mode == "template":
        if not video_ids:
            raise ValueError("原始参考视频已丢失")
        return await create_from_template(db, video_ids, instruction, parent_id=record_id)

    elif mode == "original":
        # Recover topic from the original record's content
        try:
            original_data = json.loads(record.content_raw)
        except Exception:
            original_data = {}
        topic = original_data.get("creative_notes", record.title or "")
        fw = record.framework_type or ""
        return await create_original(db, topic, fw, instruction, parent_id=record_id)

    elif mode == "auto_learn":
        if not author_ids:
            raise ValueError("原始对标账号已丢失")
        return await auto_learn_create(db, author_ids, instruction, parent_id=record_id)

    else:
        raise ValueError(f"不支持的创作模式: {mode}")


# ═══════════════════════════════════════════════════════════════════════════
# Record CRUD
# ═══════════════════════════════════════════════════════════════════════════

async def get_records(
    db: AsyncSession,
    page: int = 1,
    page_size: int = 20,
    mode: str = "",
    status: str = "",
    search: str = "",
    is_favorite: Optional[bool] = None,
) -> tuple[list[dict], int]:
    """List creation records with filtering and pagination."""
    from sqlalchemy import func, or_

    query = select(CreationRecord)
    count_query = select(func.count(CreationRecord.id))

    if mode:
        query = query.where(CreationRecord.mode == mode)
        count_query = count_query.where(CreationRecord.mode == mode)
    if status:
        query = query.where(CreationRecord.status == status)
        count_query = count_query.where(CreationRecord.status == status)
    if is_favorite is not None:
        query = query.where(CreationRecord.is_favorite == is_favorite)
        count_query = count_query.where(CreationRecord.is_favorite == is_favorite)
    if search:
        pattern = f"%{search}%"
        search_filter = or_(
            CreationRecord.title.like(pattern),
            CreationRecord.hook.like(pattern),
            CreationRecord.content_raw.like(pattern),
        )
        query = query.where(search_filter)
        count_query = count_query.where(search_filter)

    total = (await db.execute(count_query)).scalar() or 0

    query = query.order_by(CreationRecord.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    records = result.scalars().all()

    return [_record_to_dict(r) for r in records], total


async def get_record(db: AsyncSession, record_id: int) -> Optional[dict]:
    """Get a single creation record."""
    result = await db.execute(
        select(CreationRecord).where(CreationRecord.id == record_id)
    )
    record = result.scalar_one_or_none()
    if not record:
        return None
    return _record_to_dict(record, full=True)


async def update_record(db: AsyncSession, record_id: int, data: dict) -> Optional[dict]:
    """Update editable fields of a creation record."""
    result = await db.execute(
        select(CreationRecord).where(CreationRecord.id == record_id)
    )
    record = result.scalar_one_or_none()
    if not record:
        return None

    for key in ["title", "hook", "body_json", "cta", "content_raw",
                 "hashtags", "seo_keywords", "status", "is_favorite"]:
        if key in data:
            setattr(record, key, data[key])

    await db.flush()
    return _record_to_dict(record, full=True)


async def delete_record(db: AsyncSession, record_id: int) -> bool:
    """Delete a creation record."""
    result = await db.execute(
        select(CreationRecord).where(CreationRecord.id == record_id)
    )
    record = result.scalar_one_or_none()
    if not record:
        return False
    await db.delete(record)
    await db.flush()
    return True


async def get_version_chain(db: AsyncSession, record_id: int) -> list[dict]:
    """Get the full version chain for a creation record (walk parent links)."""
    chain = []
    current_id = record_id
    visited = set()

    while current_id and current_id not in visited:
        visited.add(current_id)
        result = await db.execute(
            select(CreationRecord).where(CreationRecord.id == current_id)
        )
        record = result.scalar_one_or_none()
        if not record:
            break
        chain.append(_record_to_dict(record))
        current_id = record.parent_id

    return list(reversed(chain))  # oldest first


def _record_to_dict(r: CreationRecord, full: bool = False) -> dict:
    """Serialize a creation record."""
    def _safe_json(val):
        if not val:
            return []
        try:
            return json.loads(val)
        except Exception:
            return []

    d = {
        "id": r.id,
        "mode": r.mode,
        "framework_type": r.framework_type or "",
        "title": r.title or "",
        "hook": r.hook or "",
        "cta": r.cta or "",
        "hashtags": _safe_json(r.hashtags),
        "seo_keywords": _safe_json(r.seo_keywords),
        "duration_estimate": r.duration_estimate or 0,
        "version": r.version,
        "parent_id": r.parent_id,
        "status": r.status,
        "is_favorite": r.is_favorite,
        "source_video_ids": _safe_json(r.source_video_ids),
        "source_author_ids": _safe_json(r.source_author_ids),
        "generation_time_ms": r.generation_time_ms or 0,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }

    if full:
        d["body"] = _safe_json(r.body_json)
        d["content_raw"] = r.content_raw or ""
        d["instruction"] = r.instruction or ""
        d["company_profile_snapshot"] = r.company_profile_snapshot or ""
        d["llm_model"] = r.llm_model or ""
        # Parse content_raw for full data access
        try:
            d["parsed_data"] = json.loads(r.content_raw) if r.content_raw else {}
        except Exception:
            d["parsed_data"] = {}
    else:
        # List view: include body for preview
        d["body"] = _safe_json(r.body_json)

    return d


# ═══════════════════════════════════════════════════════════════════════════
# Legacy compatibility — generate_content_brief (keeps old API working)
# ═══════════════════════════════════════════════════════════════════════════

async def generate_content_brief(
    db: AsyncSession,
    video_ids: list[int],
    custom_instruction: str = "",
) -> str:
    """Generate content brief / topic suggestions (legacy API)."""
    videos = await _load_videos(db, video_ids)
    if not videos:
        raise ValueError("未找到指定的视频")

    viral_content = _build_video_content_block(videos)

    tpl = await _get_prompt_template(db, "content_brief")
    if not tpl:
        raise ValueError("选题建议提示词模板未配置")

    variables = {
        "viral_videos_content": viral_content,
        "custom_instruction": f"\n【额外要求】\n{custom_instruction}" if custom_instruction else "",
    }

    messages = [
        {"role": "system", "content": tpl.system_prompt},
        {"role": "user", "content": _render_template(tpl.user_prompt_template, variables)},
    ]

    return await chat_completion(messages, slot=ModelSlot.FAST, max_tokens=1800, temperature=0.6)
