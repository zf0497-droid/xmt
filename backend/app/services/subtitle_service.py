"""Subtitle / transcript extraction service.

Four-layer strategy:
  1. Existing subtitle URL in database (from crawl)
  2. Fetch subtitle URL from Douyin video detail API
  3. DashScope Fun-ASR (cloud speech recognition)
  4. Video description as last resort
"""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.video import Video
from app.core.subtitle_parser import download_and_parse_subtitle
from app.core.dashscope_asr import transcribe_from_url
from app.core.crawler import fetch_video_detail
from app.services.entity_ssot_service import upsert_video_ssot
from app.utils.helpers import format_count

logger = logging.getLogger(__name__)


async def extract_transcript(
    db: AsyncSession, video: Video, author_nickname: str = "", *, force: bool = False,
) -> dict:
    """Extract transcript for a video using the four-layer strategy.

    If a high-quality transcript already exists (source is subtitle or asr),
    returns it directly without re-extraction unless force=True.

    Returns dict with 'transcript', 'source', and 'formatted' fields.
    """
    # Cache check: skip extraction if high-quality transcript already exists
    if not force and video.transcript and video.transcript.strip():
        existing_source = video.transcript_source or ""
        if existing_source in ("subtitle", "asr"):
            logger.info(
                f"Transcript cache hit for {video.aweme_id}: "
                f"source={existing_source}, len={len(video.transcript)}"
            )
            formatted = _format_transcript_output(video, video.transcript, existing_source, author_nickname)
            return {
                "video_id": video.id,
                "transcript": video.transcript,
                "source": existing_source,
                "desc": video.desc,
                "formatted": formatted,
            }

    transcript = ""
    source = "none"

    # Layer 1: Try existing subtitle URL from database
    if video.subtitle_url:
        logger.info(f"[Layer 1] Trying existing subtitle URL for video {video.aweme_id}")
        subtitle_text = await download_and_parse_subtitle(video.subtitle_url)
        if subtitle_text and len(subtitle_text.strip()) > 5:
            transcript = subtitle_text
            source = "subtitle"
            logger.info(f"[Layer 1] Subtitle extracted: {len(transcript)} chars")

    # Layer 2: Fetch subtitle URL from video detail API
    if not transcript:
        logger.info(f"[Layer 2] Fetching video detail for subtitle URL: {video.aweme_id}")
        try:
            detail = await fetch_video_detail(video.aweme_id)
            if detail and detail.get("subtitle_url"):
                subtitle_url = detail["subtitle_url"]
                logger.info(f"[Layer 2] Found subtitle URL: {subtitle_url[:80]}...")

                # Save subtitle_url to database for future use
                video = await upsert_video_ssot(
                    db,
                    aweme_id=video.aweme_id,
                    author_id=video.author_id,
                    subtitle_url=subtitle_url,
                )
                await db.flush()

                subtitle_text = await download_and_parse_subtitle(subtitle_url)
                if subtitle_text and len(subtitle_text.strip()) > 5:
                    transcript = subtitle_text
                    source = "subtitle"
                    logger.info(f"[Layer 2] Subtitle extracted: {len(transcript)} chars")
                else:
                    logger.info("[Layer 2] Subtitle URL found but content empty or too short")
            else:
                logger.info("[Layer 2] No subtitle URL found in video detail")
        except Exception as e:
            logger.error(f"[Layer 2] Video detail fetch failed: {e}")

    # Layer 3: DashScope Fun-ASR (cloud speech recognition)
    if not transcript:
        video_url = video.video_url
        # For search-imported/stale URLs, refresh from author post list first.
        try:
            from app.services.video_service import ensure_fresh_video_url
            refreshed = await ensure_fresh_video_url(db, video, force=not bool(video_url))
            if refreshed:
                video_url = refreshed
        except Exception as e:
            logger.warning(f"[Layer 3] URL refresh before ASR failed: {e}")

        # 如果仍没有video_url，用真实Cookie重新获取视频详情
        if not video_url:
            logger.info(f"[Layer 3] No video URL, trying fetch_video_detail with real cookie for {video.aweme_id}")
            try:
                from app.config import get_cookie
                real_cookie = get_cookie()
                if real_cookie:
                    detail = await fetch_video_detail(video.aweme_id, cookie_str=real_cookie, bypass_breaker=True)
                    if detail and detail.get("video_url"):
                        video_url = detail["video_url"]
                        # 同时更新数据库
                        video = await upsert_video_ssot(
                            db, aweme_id=video.aweme_id, author_id=video.author_id,
                            video_url=video_url,
                        )
                        await db.flush()
                        logger.info(f"[Layer 3] Got video URL via real cookie: {video_url[:80]}...")
            except Exception as e:
                logger.warning(f"[Layer 3] Real cookie fetch failed: {e}")

        if not video_url:
            logger.info("[Layer 3] No video URL available, skipping ASR")
        else:
            logger.info(f"[Layer 3] Starting DashScope ASR for video {video.aweme_id}")
            try:
                asr_text = await transcribe_from_url(video_url)
                if asr_text and len(asr_text.strip()) > 5:
                    transcript = asr_text
                    source = "asr"
                    logger.info(f"[Layer 3] DashScope transcription: {len(transcript)} chars")
                else:
                    logger.info("[Layer 3] DashScope returned empty or too short")
            except Exception as e:
                logger.error(f"[Layer 3] DashScope ASR failed: {e}")

    # Layer 4: Use description as absolute last resort
    if not transcript and video.desc:
        import re
        # Strip hashtags to get cleaner text
        clean = re.sub(r"#\S+", "", video.desc).strip()
        if clean:
            transcript = clean
            source = "desc"
            logger.info(f"[Layer 4] Using description: {len(transcript)} chars")

    # Save to database (SSOT)
    video = await upsert_video_ssot(
        db,
        aweme_id=video.aweme_id,
        author_id=video.author_id,
        transcript=transcript,
        transcript_source=source,
    )

    # Emit notification for transcript completion
    try:
        from app.services.notification_service import emit_notification
        source_label = {
            "subtitle": "抖音字幕", "asr": "AI语音识别", "whisper": "AI语音识别", "desc": "视频描述",
        }.get(source, "")
        if source and source != "none":
            desc_short = (video.desc or "")[:40]
            await emit_notification(
                db,
                type="transcript_done",
                title="文案提取完成",
                message=f"「{desc_short}」通过{source_label}提取成功",
                level="success",
                video_id=video.id,
                author_id=video.author_id,
                link_url=f"/videos/{video.id}",
                cover_url=video.cover_url or "",
                push_to_webhook=False,
            )
    except Exception as e:
        logger.warning(f"Failed to emit transcript notification: {e}")

    await db.commit()

    # Build formatted output
    formatted = _format_transcript_output(video, transcript, source, author_nickname)

    return {
        "video_id": video.id,
        "transcript": transcript,
        "source": source,
        "desc": video.desc,
        "formatted": formatted,
    }


def _format_transcript_output(
    video: Video,
    transcript: str,
    source: str,
    author_nickname: str,
) -> str:
    """Format the transcript into a structured output."""
    import re
    hashtags = re.findall(r"#\S+", video.desc or "")
    clean_desc = re.sub(r"#\S+", "", video.desc or "").strip()

    lines = []
    lines.append(f"[{clean_desc or '无标题'}]")

    if video.publish_time:
        lines.append(f"发布时间: {video.publish_time.strftime('%Y-%m-%d %H:%M')}")
    if author_nickname:
        lines.append(f"博主: @{author_nickname}")

    lines.append("")
    lines.append("--- 视频文案 ---")
    if transcript:
        lines.append(transcript)
    else:
        lines.append("(未能提取文案)")

    if hashtags:
        lines.append("")
        lines.append("--- 话题标签 ---")
        lines.append(" ".join(hashtags))

    lines.append("")
    lines.append("--- 数据表现 ---")
    metrics = (
        f"播放: {format_count(video.play_count)} | "
        f"点赞: {format_count(video.digg_count)} | "
        f"评论: {format_count(video.comment_count)} | "
        f"分享: {format_count(video.share_count)}"
    )
    lines.append(metrics)

    viral_score = getattr(video, 'viral_score', 0) or 0
    viral_level = getattr(video, 'viral_level', 'normal') or 'normal'
    lines.append(f"爆款评分: {viral_score:.0f}/100 ({viral_level})")

    source_label = {
        "subtitle": "抖音原生字幕",
        "asr": "AI语音识别(DashScope)",
        "whisper": "AI语音识别(Whisper)",
        "desc": "视频描述(非语音文案)",
        "none": "未提取",
    }.get(source, source)
    lines.append(f"文案来源: {source_label}")

    return "\n".join(lines)
