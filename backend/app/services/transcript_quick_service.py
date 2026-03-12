"""Lightweight transcript extraction for search result videos.

Prioritizes subtitle URL extraction (if available) over full ASR.
Falls back to video description for quick screening.

Used by the two-level filter funnel (Phase 4) when Level 1 returns "uncertain".
"""

import logging
from typing import Optional

from app.core.crawler import fetch_video_detail

logger = logging.getLogger(__name__)


async def quick_extract_transcript(aweme_id: str) -> str:
    """Extract transcript or text content for a video as cheaply as possible.

    Priority:
      1. Subtitle/caption URL from video detail (if Douyin provides it)
      2. Video description from detail API
      3. Empty string as fallback

    Args:
        aweme_id: The video's aweme_id.

    Returns:
        Transcript or description text. Empty string if nothing available.
    """
    try:
        detail = await fetch_video_detail(aweme_id)
        if not detail:
            logger.debug(f"No detail available for {aweme_id}")
            return ""

        # Try subtitle/caption URL first
        transcript = await _try_extract_subtitles(detail)
        if transcript:
            return transcript

        # Fallback to video description
        desc = detail.get("desc", "") or ""
        return desc.strip()

    except Exception as e:
        logger.warning(f"Quick transcript extraction failed for {aweme_id}: {e}")
        return ""


async def _try_extract_subtitles(detail: dict) -> Optional[str]:
    """Try to extract subtitle text from video detail response.

    Douyin sometimes provides subtitle URLs in the video data.
    """
    try:
        # Check for subtitle/caption data in various possible locations
        # Location 1: video.subtitle
        subtitle_info = detail.get("video", {}).get("subtitle") or {}
        if subtitle_info:
            # Some formats have direct text
            if isinstance(subtitle_info, str):
                return subtitle_info
            if isinstance(subtitle_info, dict):
                text = subtitle_info.get("text", "")
                if text:
                    return text

        # Location 2: caption structure
        caption = detail.get("caption", "") or detail.get("share_info", {}).get("share_desc", "")
        if caption and len(caption) > 50:  # Must be substantial
            return caption

        # Location 3: SEO description (sometimes has full transcript)
        seo_info = detail.get("seo_info", {})
        if seo_info:
            ocr_content = seo_info.get("ocr_content", "")
            if ocr_content and len(ocr_content) > 30:
                return ocr_content

        return None

    except Exception:
        return None
