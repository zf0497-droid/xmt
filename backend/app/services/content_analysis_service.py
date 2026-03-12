"""Content analysis service - LLM-powered video and author analysis."""

import json
import logging
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.video import Video
from app.models.author import Author
from app.models.content_analysis import ContentAnalysis
from app.models.prompt_template import PromptTemplate
from app.services.llm_service import chat_completion
from app.config import settings
from app.utils.helpers import format_count

logger = logging.getLogger(__name__)


def _build_metrics_summary(video: Video) -> str:
    """Build a human-readable metrics summary for a video."""
    return (
        f"播放: {format_count(video.play_count)} | "
        f"点赞: {format_count(video.digg_count)} | "
        f"评论: {format_count(video.comment_count)} | "
        f"收藏: {format_count(video.collect_count)} | "
        f"分享: {format_count(video.share_count)} | "
        f"爆款评分: {video.viral_score:.0f}/100 ({video.viral_level})"
    )


def _build_author_info(author: Author) -> str:
    """Build a human-readable author info string."""
    return (
        f"昵称: {author.nickname}\n"
        f"粉丝: {format_count(author.follower_count)}\n"
        f"总获赞: {format_count(author.total_favorited)}\n"
        f"作品数: {author.aweme_count}\n"
        f"简介: {author.signature or '无'}"
    )


async def _get_prompt_template(db: AsyncSession, task_type: str) -> Optional[PromptTemplate]:
    """Load a prompt template by task type."""
    result = await db.execute(
        select(PromptTemplate).where(
            PromptTemplate.task_type == task_type,
            PromptTemplate.is_active == True,
        )
    )
    return result.scalar_one_or_none()


def _render_template(template: str, variables: dict) -> str:
    """Render a prompt template by replacing {var} placeholders."""
    result = template
    for key, value in variables.items():
        result = result.replace("{" + key + "}", str(value))
    return result


async def analyze_video(db: AsyncSession, video_id: int) -> dict:
    """Analyze a single video using LLM.

    Returns a dict with analysis fields.
    """
    # Load video
    result = await db.execute(
        select(Video, Author)
        .join(Author, Video.author_id == Author.id, isouter=True)
        .where(Video.id == video_id)
    )
    row = result.first()
    if not row:
        raise ValueError("视频不存在")

    video, author = row[0], row[1]

    transcript = video.transcript or ""
    if not transcript or transcript.strip() == "" or video.transcript_source in ("none", ""):
        raise ValueError("该视频尚未提取文案，请先提取文案后再分析")

    # Load prompt template
    tpl = await _get_prompt_template(db, "video_analysis")
    if not tpl:
        raise ValueError("分析提示词模板未配置")

    # Build variables
    variables = {
        "video_desc": video.desc or "无",
        "video_transcript": transcript,
        "metrics_summary": _build_metrics_summary(video),
        "author_info": _build_author_info(author) if author else "未知博主",
    }

    # Call LLM
    messages = [
        {"role": "system", "content": tpl.system_prompt},
        {"role": "user", "content": _render_template(tpl.user_prompt_template, variables)},
    ]
    llm_response = await chat_completion(messages)

    # Try to parse JSON from response
    analysis_data = _parse_analysis_json(llm_response)

    # Save to database
    existing = await db.execute(
        select(ContentAnalysis).where(ContentAnalysis.video_id == video_id)
    )
    analysis = existing.scalar_one_or_none()

    if analysis:
        analysis.hook_analysis = analysis_data.get("hook_analysis", "")
        analysis.structure_analysis = analysis_data.get("content_structure", "")
        analysis.emotion_flow = analysis_data.get("emotion_flow", "")
        analysis.key_topics = analysis_data.get("key_topics", "")
        analysis.cta_analysis = analysis_data.get("cta_strategy", "")
        analysis.writing_style = analysis_data.get("writing_style", "")
        analysis.viral_factors = analysis_data.get("viral_factors", "")
        analysis.reusable_patterns = analysis_data.get("reusable_patterns", "")
        analysis.full_analysis = llm_response
        analysis.model_used = settings.llm_model
        analysis.updated_at = datetime.utcnow()
    else:
        analysis = ContentAnalysis(
            video_id=video_id,
            hook_analysis=analysis_data.get("hook_analysis", ""),
            structure_analysis=analysis_data.get("content_structure", ""),
            emotion_flow=analysis_data.get("emotion_flow", ""),
            key_topics=analysis_data.get("key_topics", ""),
            cta_analysis=analysis_data.get("cta_strategy", ""),
            writing_style=analysis_data.get("writing_style", ""),
            viral_factors=analysis_data.get("viral_factors", ""),
            reusable_patterns=analysis_data.get("reusable_patterns", ""),
            full_analysis=llm_response,
            model_used=settings.llm_model,
        )
        db.add(analysis)

    await db.flush()

    return {
        "video_id": video_id,
        "hook_analysis": analysis.hook_analysis,
        "structure_analysis": analysis.structure_analysis,
        "emotion_flow": analysis.emotion_flow,
        "key_topics": analysis.key_topics,
        "cta_analysis": analysis.cta_analysis,
        "writing_style": analysis.writing_style,
        "viral_factors": analysis.viral_factors,
        "reusable_patterns": analysis.reusable_patterns,
        "full_analysis": analysis.full_analysis,
        "model_used": analysis.model_used,
    }


async def analyze_author_strategy(db: AsyncSession, author_id: int) -> str:
    """Analyze an author's content strategy using LLM."""
    # Load author
    result = await db.execute(select(Author).where(Author.id == author_id))
    author = result.scalar_one_or_none()
    if not author:
        raise ValueError("博主不存在")

    # Load top videos with transcripts
    result = await db.execute(
        select(Video)
        .where(Video.author_id == author_id, Video.transcript != "")
        .order_by(Video.viral_score.desc())
        .limit(10)
    )
    top_videos = result.scalars().all()

    if len(top_videos) < 2:
        raise ValueError("该博主已提取文案的视频不足2条，请先批量提取文案")

    # Build content summary
    top_videos_content = ""
    for i, v in enumerate(top_videos, 1):
        top_videos_content += (
            f"\n--- 视频{i} (爆款分: {v.viral_score:.0f}) ---\n"
            f"标题: {v.desc or '无'}\n"
            f"数据: {_build_metrics_summary(v)}\n"
            f"文案: {v.transcript[:500]}\n"
        )

    # Build author stats
    result = await db.execute(
        select(Video).where(Video.author_id == author_id)
    )
    all_videos = result.scalars().all()
    total = len(all_videos)
    viral_count = sum(1 for v in all_videos if v.viral_level in ("viral", "super_viral"))
    avg_score = sum(v.viral_score or 0 for v in all_videos) / total if total else 0

    author_stats = (
        f"总视频数: {total}\n"
        f"爆款数: {viral_count}\n"
        f"爆款率: {viral_count/total*100:.1f}%\n"
        f"平均爆款分: {avg_score:.1f}\n"
    )

    # Load prompt template
    tpl = await _get_prompt_template(db, "author_strategy")
    if not tpl:
        raise ValueError("策略分析提示词模板未配置")

    variables = {
        "author_info": _build_author_info(author),
        "top_videos_content": top_videos_content,
        "author_stats": author_stats,
    }

    messages = [
        {"role": "system", "content": tpl.system_prompt},
        {"role": "user", "content": _render_template(tpl.user_prompt_template, variables)},
    ]

    return await chat_completion(messages)


async def analyze_viral_patterns(db: AsyncSession, video_ids: list[int]) -> str:
    """Analyze common patterns across multiple viral videos."""
    result = await db.execute(
        select(Video).where(Video.id.in_(video_ids))
    )
    videos = result.scalars().all()

    if len(videos) < 2:
        raise ValueError("请选择至少2条视频进行分析")

    viral_videos_content = ""
    for i, v in enumerate(videos, 1):
        transcript = v.transcript or v.desc or "无文案"
        viral_videos_content += (
            f"\n--- 视频{i} (爆款分: {v.viral_score:.0f}) ---\n"
            f"标题: {v.desc or '无'}\n"
            f"数据: {_build_metrics_summary(v)}\n"
            f"文案: {transcript[:500]}\n"
        )

    tpl = await _get_prompt_template(db, "viral_pattern")
    if not tpl:
        raise ValueError("爆款模式分析提示词模板未配置")

    variables = {"viral_videos_content": viral_videos_content}

    messages = [
        {"role": "system", "content": tpl.system_prompt},
        {"role": "user", "content": _render_template(tpl.user_prompt_template, variables)},
    ]

    return await chat_completion(messages)


def _parse_analysis_json(text: str) -> dict:
    """Try to extract JSON from LLM response text."""
    # Try direct JSON parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try to find JSON block in markdown code fence
    import re
    match = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass

    # Try to find JSON object in text
    match = re.search(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    # Fallback: return full text as full_analysis
    return {"full_analysis": text}
