"""Subtitle file parser - handles SRT and WebVTT formats."""

import re
import logging
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


def parse_srt(content: str) -> str:
    """Parse SRT subtitle content to plain text."""
    lines = content.strip().split("\n")
    texts = []
    for line in lines:
        line = line.strip()
        # Skip sequence numbers, timestamps, and empty lines
        if not line:
            continue
        if re.match(r"^\d+$", line):
            continue
        if re.match(r"\d{2}:\d{2}:\d{2}", line):
            continue
        # Remove HTML tags
        line = re.sub(r"<[^>]+>", "", line)
        if line:
            texts.append(line)

    return "\n".join(texts)


def parse_webvtt(content: str) -> str:
    """Parse WebVTT subtitle content to plain text."""
    lines = content.strip().split("\n")
    texts = []
    skip_header = True
    for line in lines:
        line = line.strip()
        # Skip WEBVTT header and metadata
        if skip_header:
            if line == "" or line.startswith("WEBVTT") or line.startswith("NOTE"):
                continue
            if "-->" in line:
                skip_header = False
                continue
            continue

        if not line:
            continue
        if "-->" in line:
            continue
        # Remove HTML tags
        line = re.sub(r"<[^>]+>", "", line)
        if line:
            texts.append(line)

    return "\n".join(texts)


async def download_and_parse_subtitle(url: str) -> Optional[str]:
    """Download a subtitle file and parse it to plain text.

    Supports SRT and WebVTT formats.
    """
    if not url:
        return None

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                logger.warning(f"Subtitle download failed: status {resp.status_code}")
                return None

            content = resp.text
            if not content.strip():
                return None

            # Detect format
            if content.strip().startswith("WEBVTT"):
                return parse_webvtt(content)
            else:
                return parse_srt(content)

    except Exception as e:
        logger.error(f"Failed to download/parse subtitle from {url}: {e}")
        return None
