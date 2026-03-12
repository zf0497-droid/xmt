"""Douyin crawler for fetching author info and video lists.

Uses two strategies:
  1. Douyin Web API (requires proper params)
  2. SSR page scraping fallback (more reliable, extracts embedded JSON)
"""

from __future__ import annotations

import re
import json
import asyncio
import logging
import urllib.parse
from typing import Optional, Dict, Any, List
from datetime import datetime

import httpx

from app.config import get_cookie

logger = logging.getLogger(__name__)

DOUYIN_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://www.douyin.com/",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

API_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://www.douyin.com/",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

USER_PROFILE_API = "https://www.douyin.com/aweme/v1/web/user/profile/other/"
USER_POST_API = "https://www.douyin.com/aweme/v1/web/aweme/post/"
VIDEO_DETAIL_API = "https://www.douyin.com/aweme/v1/web/aweme/detail/"


def _build_headers(for_page: bool = False, cookie_str: Optional[str] = None) -> Dict[str, str]:
    """Build request headers with cookie.

    Args:
        for_page:   Use page headers (vs API headers).
        cookie_str: Explicit cookie string. If None, falls back to global get_cookie().
    """
    headers = dict(DOUYIN_HEADERS if for_page else API_HEADERS)
    cookie = cookie_str if cookie_str is not None else get_cookie()
    if cookie:
        headers["Cookie"] = cookie
    return headers


def extract_sec_uid(url_or_id: str) -> Optional[str]:
    """Extract sec_uid from a Douyin URL or direct sec_uid string."""
    url_or_id = url_or_id.strip()
    if url_or_id.startswith("MS4wLjAB"):
        return url_or_id
    match = re.search(r"/user/([A-Za-z0-9_=\-]+)", url_or_id)
    if match:
        return match.group(1)
    return None


async def fetch_author_aweme_count(
    sec_uid: str, cookie_str: Optional[str] = None,
) -> Optional[int]:
    """Lightweight profile probe — returns only aweme_count (one API call).

    Used by the sniff job to detect new publications without fetching the full
    video list.  Returns None on any error so callers can skip gracefully.
    """
    try:
        headers = _build_headers(cookie_str=cookie_str)
        params = {
            "sec_user_id": sec_uid,
            "device_platform": "webapp",
            "aid": "6383",
        }
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
            resp = await client.get(USER_PROFILE_API, params=params, headers=headers)
            data = resp.json()
            user = data.get("user") or {}
            count = user.get("aweme_count")
            return int(count) if count is not None else None
    except Exception as e:
        logger.warning(f"Sniff profile failed for {sec_uid}: {e}")
        return None


async def resolve_short_url(url: str) -> Optional[str]:
    """Resolve a Douyin short URL (v.douyin.com) to get the full URL."""
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=10) as client:
            resp = await client.get(url, headers=_build_headers(for_page=True))
            return str(resp.url)
    except Exception as e:
        logger.error(f"Failed to resolve short URL {url}: {e}")
        return None


# ---------------------------------------------------------------------------
# Author info
# ---------------------------------------------------------------------------

async def fetch_author_info(sec_uid: str) -> Optional[Dict[str, Any]]:
    """Fetch author profile information. Tries API first, then SSR page."""
    headers = _build_headers()
    params = {
        "sec_user_id": sec_uid,
        "publish_video_strategy_type": "2",
        "device_platform": "webapp",
        "aid": "6383",
    }

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(USER_PROFILE_API, params=params, headers=headers)
            if resp.status_code == 200:
                try:
                    data = resp.json()
                except Exception:
                    data = {}
                user = data.get("user")
                if user and user.get("nickname"):
                    return _parse_user_object(user, sec_uid)

            # Fallback: SSR page
            logger.info(f"API user info failed, trying SSR page for {sec_uid}")
            return await _fetch_author_from_page(client, sec_uid)

    except Exception as e:
        logger.error(f"Failed to fetch author info for {sec_uid}: {e}")
    return None


async def _fetch_author_from_page(client: httpx.AsyncClient, sec_uid: str) -> Optional[Dict[str, Any]]:
    """Scrape author info from the SSR profile page."""
    headers = _build_headers(for_page=True)
    try:
        resp = await client.get(f"https://www.douyin.com/user/{sec_uid}", headers=headers)
        if resp.status_code != 200:
            return None
        return _parse_ssr_page(resp.text, sec_uid)
    except Exception as e:
        logger.error(f"SSR page fetch failed for {sec_uid}: {e}")
        return None


def _parse_user_object(user: dict, sec_uid: str) -> Dict[str, Any]:
    """Normalize a user dict from API or SSR into our format."""
    avatar = ""
    for key in ("avatar_larger", "avatar_thumb", "avatar_medium"):
        av = user.get(key)
        if isinstance(av, dict):
            urls = av.get("url_list", [])
            if urls:
                avatar = urls[0]
                break
        elif isinstance(av, str) and av:
            avatar = av
            break

    return {
        "sec_uid": sec_uid,
        "nickname": user.get("nickname", ""),
        "avatar_url": avatar,
        "signature": user.get("signature", ""),
        "unique_id": user.get("unique_id", "") or str(user.get("short_id", "")),
        "follower_count": _safe_int(user.get("follower_count", user.get("followerCount", 0))),
        "following_count": _safe_int(user.get("following_count", user.get("followingCount", 0))),
        "aweme_count": _safe_int(user.get("aweme_count", user.get("awemeCount", 0))),
        "total_favorited": _safe_int(user.get("total_favorited", user.get("totalFavorited", 0))),
    }


# ---------------------------------------------------------------------------
# Video fetching - primary strategy: SSR page scraping
# ---------------------------------------------------------------------------

async def fetch_all_author_videos(
    sec_uid: str, max_pages: int = 5, cookie_str: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Fetch videos for an author.

    Args:
        sec_uid:    Author's sec_uid.
        max_pages:  Maximum API pages to fetch.
        cookie_str: Explicit cookie string (from pool). None = use global cookie.

    Strategy:
      1. Try scraping the SSR profile page (most reliable, no anti-bot)
      2. Fallback to the API endpoint
    """
    # Strategy 1: SSR page
    videos = await _fetch_videos_from_page(sec_uid, cookie_str=cookie_str)
    if videos:
        logger.info(f"SSR page returned {len(videos)} videos for {sec_uid}")
        return videos

    # Strategy 2: API
    logger.info(f"SSR video fetch empty, trying API for {sec_uid}")
    all_videos = []
    cursor = 0
    for _ in range(max_pages):
        result = await _fetch_videos_from_api(sec_uid, max_cursor=cursor, cookie_str=cookie_str)
        all_videos.extend(result["videos"])
        if not result["has_more"]:
            break
        cursor = result["max_cursor"]
        await asyncio.sleep(1)

    logger.info(f"API returned {len(all_videos)} videos for {sec_uid}")
    return all_videos


async def _fetch_videos_from_page(
    sec_uid: str, cookie_str: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Extract video list from the SSR profile page's embedded JSON."""
    headers = _build_headers(for_page=True, cookie_str=cookie_str)
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            resp = await client.get(f"https://www.douyin.com/user/{sec_uid}", headers=headers)
            if resp.status_code != 200:
                logger.warning(f"SSR page returned {resp.status_code}")
                return []
            return _extract_videos_from_html(resp.text)
    except Exception as e:
        logger.error(f"SSR video fetch error for {sec_uid}: {e}")
        return []


def _extract_videos_from_html(html: str) -> List[Dict[str, Any]]:
    """Parse video data from embedded JSON in the Douyin profile page."""
    videos = []

    # Strategy A: Look for RENDER_DATA script tag (URL-encoded JSON)
    render_match = re.search(r'<script\s+id="RENDER_DATA"[^>]*>(.*?)</script>', html, re.DOTALL)
    if render_match:
        try:
            decoded = urllib.parse.unquote(render_match.group(1))
            data = json.loads(decoded)
            videos = _find_aweme_list_in_data(data)
            if videos:
                logger.info(f"Found {len(videos)} videos from RENDER_DATA")
                return videos
        except Exception as e:
            logger.debug(f"RENDER_DATA parse failed: {e}")

    # Strategy B: Look for self.__pace_f.push pattern (newer Douyin pages)
    pace_matches = re.findall(r'self\.__pace_f\.push\(\[1,"[^:]+:(.*?)"\]\)', html)
    for raw in pace_matches:
        try:
            # The content is JSON-escaped
            unescaped = raw.encode().decode('unicode_escape')
            data = json.loads(unescaped)
            videos = _find_aweme_list_in_data(data)
            if videos:
                logger.info(f"Found {len(videos)} videos from __pace_f")
                return videos
        except Exception:
            continue

    # Strategy C: Look for any JSON blob with aweme_list or awemeList
    for pattern in [
        r'"aweme_list"\s*:\s*(\[.*?\])\s*[,}]',
        r'"awemeList"\s*:\s*(\[.*?\])\s*[,}]',
        r'"post"\s*:\s*\{[^}]*"list"\s*:\s*(\[.*?\])',
    ]:
        match = re.search(pattern, html, re.DOTALL)
        if match:
            try:
                aweme_list = json.loads(match.group(1))
                if isinstance(aweme_list, list) and len(aweme_list) > 0:
                    result = []
                    for item in aweme_list:
                        vd = _parse_video_data(item)
                        if vd:
                            result.append(vd)
                    if result:
                        logger.info(f"Found {len(result)} videos from regex pattern")
                        return result
            except Exception:
                continue

    logger.warning("No videos found in SSR page HTML")
    return videos


def _find_aweme_list_in_data(data: Any, depth: int = 0) -> List[Dict[str, Any]]:
    """Recursively search for video list in parsed SSR JSON."""
    if depth > 8:
        return []

    if isinstance(data, dict):
        # Check for aweme_list / awemeList / post.list
        for key in ("aweme_list", "awemeList"):
            val = data.get(key)
            if isinstance(val, list) and len(val) > 0:
                # Verify it looks like video data
                first = val[0]
                if isinstance(first, dict) and ("aweme_id" in first or "awemeId" in first or "desc" in first):
                    result = []
                    for item in val:
                        vd = _parse_video_data(item)
                        if vd:
                            result.append(vd)
                    if result:
                        return result

        # Also check "post" -> "data" pattern
        post = data.get("post")
        if isinstance(post, dict):
            sub = _find_aweme_list_in_data(post, depth + 1)
            if sub:
                return sub

        # Recurse into values
        for v in data.values():
            if isinstance(v, (dict, list)):
                sub = _find_aweme_list_in_data(v, depth + 1)
                if sub:
                    return sub

    elif isinstance(data, list):
        for item in data:
            if isinstance(item, (dict, list)):
                sub = _find_aweme_list_in_data(item, depth + 1)
                if sub:
                    return sub

    return []


# ---------------------------------------------------------------------------
# Video fetching - API fallback
# ---------------------------------------------------------------------------

async def _fetch_videos_from_api(
    sec_uid: str,
    max_cursor: int = 0,
    count: int = 20,
    cookie_str: Optional[str] = None,
) -> Dict[str, Any]:
    """Fetch videos via the Douyin API endpoint."""
    headers = _build_headers(cookie_str=cookie_str)
    params = {
        "sec_user_id": sec_uid,
        "max_cursor": str(max_cursor),
        "count": str(count),
        "publish_video_strategy_type": "2",
        "device_platform": "webapp",
        "aid": "6383",
        "version_code": "170400",
        "version_name": "17.4.0",
    }

    result = {"videos": [], "has_more": False, "max_cursor": 0}

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(USER_POST_API, params=params, headers=headers)
            if resp.status_code != 200:
                logger.error(f"Video API returned status {resp.status_code}")
                return result

            try:
                data = resp.json()
            except Exception:
                logger.error("Video API returned non-JSON response")
                return result

            logger.debug(f"API response keys: {list(data.keys())}, status_code={data.get('status_code')}")

            aweme_list = data.get("aweme_list")
            if aweme_list is None:
                aweme_list = []
                logger.warning(f"aweme_list is None in API response. status_code={data.get('status_code')}")

            result["has_more"] = bool(data.get("has_more", 0))
            result["max_cursor"] = data.get("max_cursor", 0)

            for aweme in aweme_list:
                video_data = _parse_video_data(aweme)
                if video_data:
                    result["videos"].append(video_data)

    except Exception as e:
        logger.error(f"API video fetch failed for {sec_uid}: {e}")

    return result


# ---------------------------------------------------------------------------
# SSR page parsing for author info
# ---------------------------------------------------------------------------

def _parse_ssr_page(html: str, sec_uid: str) -> Optional[Dict[str, Any]]:
    """Parse author info from SSR page."""
    # Try RENDER_DATA
    render_match = re.search(r'<script\s+id="RENDER_DATA"[^>]*>(.*?)</script>', html, re.DOTALL)
    if render_match:
        try:
            decoded = urllib.parse.unquote(render_match.group(1))
            data = json.loads(decoded)
            user = _find_user_in_data(data, sec_uid)
            if user:
                return user
        except Exception:
            pass

    # Try __pace_f
    pace_matches = re.findall(r'self\.__pace_f\.push\(\[1,"[^:]+:(.*?)"\]\)', html)
    for raw in pace_matches:
        try:
            unescaped = raw.encode().decode('unicode_escape')
            data = json.loads(unescaped)
            user = _find_user_in_data(data, sec_uid)
            if user:
                return user
        except Exception:
            continue

    return None


def _find_user_in_data(data: Any, sec_uid: str, depth: int = 0) -> Optional[Dict[str, Any]]:
    """Recursively find user data in parsed JSON."""
    if depth > 8:
        return None

    if isinstance(data, dict):
        if "nickname" in data and ("sec_uid" in data or "secUid" in data or "sec_user_id" in data):
            uid = data.get("sec_uid", data.get("secUid", data.get("sec_user_id", "")))
            if uid == sec_uid or not uid:
                return _parse_user_object(data, sec_uid)

        # Check common wrapper keys
        for key in ("user", "userInfo", "owner", "author"):
            sub = data.get(key)
            if isinstance(sub, dict):
                result = _find_user_in_data(sub, sec_uid, depth + 1)
                if result:
                    return result

        for v in data.values():
            if isinstance(v, (dict, list)):
                result = _find_user_in_data(v, sec_uid, depth + 1)
                if result:
                    return result

    elif isinstance(data, list):
        for item in data:
            if isinstance(item, (dict, list)):
                result = _find_user_in_data(item, sec_uid, depth + 1)
                if result:
                    return result

    return None


# ---------------------------------------------------------------------------
# Video data parsing
# ---------------------------------------------------------------------------

def _parse_video_data(aweme: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Parse a single video item from API or SSR data."""
    try:
        aweme_id = str(aweme.get("aweme_id", aweme.get("awemeId", "")))
        if not aweme_id:
            return None

        video_info = aweme.get("video", {}) or {}
        statistics = aweme.get("statistics", aweme.get("stats", {})) or {}

        video_url = _extract_video_url(video_info)
        cover_url = _extract_cover_url(video_info, aweme)
        subtitle_url = _extract_subtitle_url(video_info, aweme)

        # Duration
        duration = video_info.get("duration", 0)
        if isinstance(duration, (int, float)) and duration > 1000:
            duration = int(duration / 1000)

        # Publish time
        create_time = aweme.get("create_time", aweme.get("createTime", 0))
        if isinstance(create_time, str):
            try:
                create_time = int(create_time)
            except ValueError:
                create_time = 0
        publish_time = datetime.utcfromtimestamp(create_time) if create_time else None

        return {
            "aweme_id": aweme_id,
            "desc": aweme.get("desc", aweme.get("title", "")),
            "cover_url": cover_url,
            "video_url": video_url,
            "duration": int(duration),
            "digg_count": _safe_int(statistics.get("digg_count", statistics.get("diggCount", 0))),
            "comment_count": _safe_int(statistics.get("comment_count", statistics.get("commentCount", 0))),
            "share_count": _safe_int(statistics.get("share_count", statistics.get("shareCount", 0))),
            "collect_count": _safe_int(statistics.get("collect_count", statistics.get("collectCount", 0))),
            "play_count": _safe_int(statistics.get("play_count", statistics.get("playCount", 0))),
            "subtitle_url": subtitle_url,
            "publish_time": publish_time,
        }
    except Exception as e:
        logger.error(f"Failed to parse video data: {e}")
        return None


def _extract_cover_url(video_info: dict, aweme: dict) -> str:
    """Extract cover image URL."""
    for source in [video_info.get("cover"), video_info.get("origin_cover"), aweme.get("cover")]:
        if isinstance(source, dict):
            urls = source.get("url_list", [])
            if urls:
                return urls[0]
        elif isinstance(source, str) and source:
            return source
    return ""


def _extract_subtitle_url(video_info: dict, aweme: dict) -> str:
    """Extract subtitle file URL."""
    # Check video.subtitle
    subtitle_info = video_info.get("subtitle")
    if isinstance(subtitle_info, list) and subtitle_info:
        for sub in subtitle_info:
            if isinstance(sub, dict):
                url = sub.get("url", sub.get("Url", ""))
                if url:
                    return url
    elif isinstance(subtitle_info, dict):
        url = subtitle_info.get("url", "")
        if url:
            return url

    # Check caption_infos
    captions = aweme.get("caption_infos", [])
    if isinstance(captions, list):
        for cap in captions:
            if isinstance(cap, dict) and cap.get("url"):
                return cap["url"]

    return ""


def _extract_video_url(video_info: Dict[str, Any]) -> str:
    """Extract the best quality no-watermark video URL."""
    bit_rate_list = video_info.get("bit_rate", video_info.get("bitRateList", []))
    if isinstance(bit_rate_list, list) and bit_rate_list:
        sorted_rates = sorted(bit_rate_list, key=lambda x: x.get("bit_rate", x.get("bitRate", 0)), reverse=True)
        for rate_item in sorted_rates:
            play_addr = rate_item.get("play_addr", rate_item.get("playAddr", {}))
            if isinstance(play_addr, dict):
                urls = play_addr.get("url_list", play_addr.get("urlList", []))
                for url in (urls or []):
                    if url:
                        return url.replace("/playwm/", "/play/")

    for key in ("play_addr", "playAddr", "download_addr", "downloadAddr"):
        addr = video_info.get(key)
        if isinstance(addr, dict):
            urls = addr.get("url_list", addr.get("urlList", []))
            for url in (urls or []):
                if url:
                    return url.replace("/playwm/", "/play/")
        elif isinstance(addr, str) and addr:
            return addr

    return ""


async def fetch_video_detail(aweme_id: str) -> Optional[Dict[str, Any]]:
    """Fetch detailed video info including subtitle URL.

    The subtitle URL is often only available in the detail API, not the list API.
    This is the key for extracting transcripts.
    """
    # Strategy 1: API (with full anti-bot params matching USER_POST_API)
    headers = _build_headers()
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(
                VIDEO_DETAIL_API,
                params={
                    "aweme_id": aweme_id,
                    "device_platform": "webapp",
                    "aid": "6383",
                    "version_code": "170400",
                    "version_name": "17.4.0",
                    "publish_video_strategy_type": "2",
                },
                headers=headers,
            )
            if resp.status_code == 200:
                try:
                    data = resp.json()
                    aweme = data.get("aweme_detail")
                    if aweme:
                        result = _extract_detail_info(aweme)
                        if result:
                            logger.info(f"Got video detail from API for {aweme_id}")
                            return result
                except Exception:
                    pass

            # Strategy 2: SSR video page
            logger.info(f"API detail failed, trying SSR page for video {aweme_id}")
            page_headers = _build_headers(for_page=True)
            resp = await client.get(
                f"https://www.douyin.com/video/{aweme_id}",
                headers=page_headers,
            )
            if resp.status_code == 200:
                result = _extract_detail_from_html(resp.text, aweme_id)
                if result:
                    logger.info(f"Got video detail from SSR page for {aweme_id}")
                    return result

    except Exception as e:
        logger.error(f"Failed to fetch video detail for {aweme_id}: {e}")

    return None


def _extract_detail_info(aweme: dict) -> Optional[Dict[str, Any]]:
    """Extract subtitle URL and other detail info from an aweme object."""
    video_info = aweme.get("video", {}) or {}
    subtitle_url = _extract_subtitle_url(video_info, aweme)

    # Also check for more subtitle sources in detail response
    # Douyin often puts auto-generated captions in different fields
    if not subtitle_url:
        # Check interaction_stickers for captions
        stickers = aweme.get("interaction_stickers", [])
        if isinstance(stickers, list):
            for sticker in stickers:
                if isinstance(sticker, dict) and sticker.get("type") == 0:
                    attr_str = sticker.get("attr", "")
                    if isinstance(attr_str, str) and attr_str:
                        try:
                            attr = json.loads(attr_str)
                            for item in attr if isinstance(attr, list) else [attr]:
                                if isinstance(item, dict):
                                    url = item.get("url", item.get("ssml_url", ""))
                                    if url:
                                        subtitle_url = url
                                        break
                        except Exception:
                            pass
                if subtitle_url:
                    break

    # Check video_subtitle field
    if not subtitle_url:
        for key in ("video_subtitle", "subtitle_info", "caption"):
            val = aweme.get(key)
            if isinstance(val, list):
                for item in val:
                    if isinstance(item, dict):
                        url = item.get("url", item.get("Url", ""))
                        if url:
                            subtitle_url = url
                            break
            elif isinstance(val, dict):
                url = val.get("url", "")
                if url:
                    subtitle_url = url
            if subtitle_url:
                break

    # Also extract metrics and cover so callers get a complete snapshot
    statistics = aweme.get("statistics", aweme.get("stats", {})) or {}
    cover_url = _extract_cover_url(video_info, aweme)

    return {
        "subtitle_url": subtitle_url,
        "desc": aweme.get("desc", ""),
        "video_url": _extract_video_url(video_info),
        "cover_url": cover_url,
        "digg_count": _safe_int(statistics.get("digg_count", statistics.get("diggCount", 0))),
        "comment_count": _safe_int(statistics.get("comment_count", statistics.get("commentCount", 0))),
        "share_count": _safe_int(statistics.get("share_count", statistics.get("shareCount", 0))),
        "collect_count": _safe_int(statistics.get("collect_count", statistics.get("collectCount", 0))),
        "play_count": _safe_int(statistics.get("play_count", statistics.get("playCount", 0))),
    }


def _extract_detail_from_html(html: str, aweme_id: str) -> Optional[Dict[str, Any]]:
    """Extract video detail from SSR video page HTML."""
    # Try RENDER_DATA
    render_match = re.search(r'<script\s+id="RENDER_DATA"[^>]*>(.*?)</script>', html, re.DOTALL)
    if render_match:
        try:
            decoded = urllib.parse.unquote(render_match.group(1))
            data = json.loads(decoded)
            aweme = _find_aweme_in_data(data, aweme_id)
            if aweme:
                return _extract_detail_info(aweme)
        except Exception:
            pass

    # Try __pace_f
    pace_matches = re.findall(r'self\.__pace_f\.push\(\[1,"[^:]+:(.*?)"\]\)', html)
    for raw in pace_matches:
        try:
            unescaped = raw.encode().decode('unicode_escape')
            data = json.loads(unescaped)
            aweme = _find_aweme_in_data(data, aweme_id)
            if aweme:
                return _extract_detail_info(aweme)
        except Exception:
            continue

    return None


def _find_aweme_in_data(data: Any, aweme_id: str, depth: int = 0) -> Optional[dict]:
    """Find a specific aweme/video object by ID in nested data."""
    if depth > 8:
        return None
    if isinstance(data, dict):
        # Check if this is the aweme we're looking for
        aid = str(data.get("aweme_id", data.get("awemeId", "")))
        if aid == aweme_id and ("video" in data or "desc" in data):
            return data

        # Check common wrapper keys
        for key in ("aweme_detail", "awemeDetail", "detail", "video"):
            sub = data.get(key)
            if isinstance(sub, dict):
                result = _find_aweme_in_data(sub, aweme_id, depth + 1)
                if result:
                    return result

        for v in data.values():
            if isinstance(v, (dict, list)):
                result = _find_aweme_in_data(v, aweme_id, depth + 1)
                if result:
                    return result

    elif isinstance(data, list):
        for item in data:
            if isinstance(item, (dict, list)):
                result = _find_aweme_in_data(item, aweme_id, depth + 1)
                if result:
                    return result

    return None


def _safe_int(val: Any) -> int:
    """Safely convert a value to int."""
    if val is None:
        return 0
    try:
        return int(val)
    except (ValueError, TypeError):
        return 0


# ---------------------------------------------------------------------------
# Douyin Search (API-first with SSR fallback)
# ---------------------------------------------------------------------------

SEARCH_GENERAL_API = "https://www.douyin.com/aweme/v1/web/general/search/single/"
SEARCH_VIDEO_API = "https://www.douyin.com/aweme/v1/web/search/item/"
SEARCH_USER_API = "https://www.douyin.com/aweme/v1/web/discover/search/"
SEARCH_SUG_API = "https://www.douyin.com/aweme/v1/web/search/sug/"

# Search pagination config
_SEARCH_MAX_RETRIES = 3
_SEARCH_RETRY_DELAY = 2.0
_SEARCH_PAGE_DELAY = 2.0  # delay between cursor pages
_SEARCH_MAX_PAGES = 15    # max pages per request (15*20 = 300 cap, typically 150-200 results)


async def search_douyin(
    keyword: str,
    search_type: str = "general",
    sort_type: int = 0,
    publish_time: int = 0,
    duration: int = 0,
    count: int = 20,
    offset: int = 0,
) -> Dict[str, Any]:
    """Search Douyin by keyword with cursor-based pagination.

    The /search/item/ (video search) API reliably supports cursor pagination.
    For 'general' and 'video' types, we aggregate multiple pages internally
    using the cursor returned by each page response.

    Args:
        keyword:      Search keyword.
        search_type:  'general' / 'video' / 'user'.
        sort_type:    0=综合 1=最多点赞 2=最新发布.
        publish_time: 0=不限 1=一天内 7=一周内 182=半年内.
        duration:     0=不限 1=<1min 2=1-5min 3=>5min.
        count:        Results per page (max 20 per API call).
        offset:       Starting cursor offset.

    Returns:
        Dict: items, has_more, cursor.
    """
    if search_type == "user":
        return await _search_users_api(keyword, count, offset)
    else:
        # Both 'general' and 'video' use the video search API
        # because it reliably supports cursor-based pagination
        return await _search_videos_paginated(keyword, sort_type, publish_time, duration, count, offset)


def _build_search_headers() -> Dict[str, str]:
    """Build headers specifically for search API.

    - Referer points to Douyin search page
    - User-Agent MUST match the one used for a_bogus signing (_COMMENT_UA)
    """
    headers = dict(API_HEADERS)
    cookie = get_cookie()
    if cookie:
        headers["Cookie"] = cookie
    headers["Referer"] = "https://www.douyin.com/search/"
    # Override User-Agent to match the one used for a_bogus signing
    headers["User-Agent"] = _COMMENT_UA
    return headers


def _generate_mstoken() -> str:
    """Generate an msToken for search API requests.

    Tries f2's real token generator first, falls back to a random token.
    """
    try:
        from f2.apps.douyin.utils import TokenManager
        return TokenManager.gen_real_msToken()
    except Exception:
        try:
            from f2.apps.douyin.utils import TokenManager
            return TokenManager.gen_false_msToken()
        except Exception:
            import base64, secrets
            return base64.b64encode(secrets.token_bytes(96)).decode()[:128]


def _sign_search_url(base_url: str, params: dict) -> str:
    """Sign a search API URL with a_bogus parameter using f2 library.

    Since ~2026-02 Douyin enforces a_bogus on search APIs too.
    Falls back to unsigned URL if signing fails.
    """
    try:
        from f2.apps.douyin.utils import ABogusManager

        # User-Agent MUST match the one used in the actual request headers
        signed = ABogusManager.model_2_endpoint(
            user_agent=_COMMENT_UA,
            base_endpoint=base_url,
            params=params,
        )
        return signed
    except Exception as e:
        logger.warning(f"Search a_bogus signing failed: {e}, falling back to unsigned URL")
        query = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{base_url}?{query}"


async def _search_api_request(
    client: httpx.AsyncClient,
    url: str,
    params: dict,
    headers: dict,
    label: str,
) -> Optional[dict]:
    """Make a search API request with retry logic. Returns parsed JSON or None.

    Uses a_bogus signing (required since ~2026-02 Douyin anti-bot upgrade).
    Falls back to unsigned request if signing fails.
    """
    for attempt in range(1, _SEARCH_MAX_RETRIES + 1):
        try:
            # Sign the URL with a_bogus (params encoded into query string)
            signed_url = _sign_search_url(url, params)

            # Use signed URL directly (params already encoded in query string)
            resp = await client.get(signed_url, headers=headers)
            if resp.status_code != 200:
                logger.warning(f"[{label}] attempt {attempt}: HTTP {resp.status_code}")
                if attempt < _SEARCH_MAX_RETRIES:
                    await asyncio.sleep(_SEARCH_RETRY_DELAY * attempt)
                continue

            data = _safe_json(resp)
            if not data:
                logger.warning(f"[{label}] attempt {attempt}: not valid JSON")
                if attempt < _SEARCH_MAX_RETRIES:
                    await asyncio.sleep(_SEARCH_RETRY_DELAY * attempt)
                continue

            status_code = data.get("status_code", -1)
            if status_code != 0:
                logger.warning(f"[{label}] attempt {attempt}: API status_code={status_code}")
                if attempt < _SEARCH_MAX_RETRIES:
                    await asyncio.sleep(_SEARCH_RETRY_DELAY * attempt)
                continue

            # Check if response has actual data (not just empty shell)
            raw_items = _get_search_raw_items(data)
            has_more = data.get("has_more", 0)
            if len(raw_items) == 0 and not has_more and attempt < _SEARCH_MAX_RETRIES:
                # Might be anti-bot empty response — retry once with delay
                logger.warning(
                    f"[{label}] attempt {attempt}: status_code=0 but empty results "
                    f"(global_doodle_config={data.get('global_doodle_config')}, "
                    f"search_nil_info={bool(data.get('search_nil_info'))})"
                )
                await asyncio.sleep(_SEARCH_RETRY_DELAY * attempt * 2)
                continue

            return data

        except Exception as e:
            logger.warning(f"[{label}] attempt {attempt}: {e}")
            if attempt < _SEARCH_MAX_RETRIES:
                await asyncio.sleep(_SEARCH_RETRY_DELAY * attempt)

    return None


def _build_search_params(
    keyword: str, sort_type: int = 0, publish_time: int = 0, duration: int = 0, count: int = 20,
) -> dict:
    """Build common search API parameters with msToken and browser fingerprint."""
    is_filter = not (sort_type == 0 and publish_time == 0 and duration == 0)
    cookie = get_cookie() or ""

    # Extract device fingerprints from cookie (set by browser)
    def _cookie_val(name: str, default: str = "") -> str:
        if f"{name}=" in cookie:
            start = cookie.index(f"{name}=") + len(name) + 1
            end = cookie.index(";", start) if ";" in cookie[start:] else len(cookie)
            end = start + cookie[start:].index(";") if ";" in cookie[start:] else len(cookie)
            return cookie[start:end]
        return default

    ms_token = _cookie_val("msToken") or _generate_mstoken()
    webid = _cookie_val("s_v_web_id")

    return {
        "keyword": keyword,
        "search_channel": "aweme_video_web",
        "sort_type": str(sort_type),
        "publish_time": str(publish_time),
        "filter_duration": str(duration),
        "search_source": "tab_search",
        "query_correct_type": "1",
        "is_filter_search": "1" if is_filter else "0",
        "from_group_id": "",
        "count": str(count),
        "device_platform": "webapp",
        "aid": "6383",
        "version_code": "170400",
        "version_name": "17.4.0",
        "cookie_enabled": "true",
        "screen_width": _cookie_val("dy_swidth", "1920"),
        "screen_height": _cookie_val("dy_sheight", "1080"),
        "browser_language": "zh-CN",
        "browser_platform": "MacIntel",
        "browser_name": "Chrome",
        "browser_version": "131.0.0.0",
        "browser_online": "true",
        "engine_name": "Blink",
        "engine_version": "131.0.0.0",
        "os_name": "Mac OS",
        "os_version": "10.15.7",
        "cpu_core_num": _cookie_val("device_web_cpu_core", "10"),
        "device_memory": _cookie_val("device_web_memory_size", "8"),
        "platform": "PC",
        "downlink": "10",
        "effective_type": "4g",
        "round_trip_time": "50",
        "webid": webid,
        "msToken": ms_token,
    }


async def _search_videos_paginated(
    keyword: str, sort_type: int, publish_time: int, duration: int,
    count: int = 20, offset: int = 0,
) -> Dict[str, Any]:
    """Search videos using cursor-based pagination.

    Aggregates up to _SEARCH_MAX_PAGES pages internally, with delays
    between pages to respect rate limits. Returns the full collected result.
    """
    headers = _build_search_headers()
    result: Dict[str, Any] = {"items": [], "has_more": False, "cursor": 0}

    base_params = _build_search_params(keyword, sort_type, publish_time, duration, count)

    all_items: List[Dict[str, Any]] = []
    cursor = offset
    search_id = ""

    try:
        async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
            for page_num in range(1, _SEARCH_MAX_PAGES + 1):
                params = {**base_params, "offset": str(cursor)}
                if search_id:
                    params["search_id"] = search_id

                data = await _search_api_request(
                    client, SEARCH_VIDEO_API, params, headers,
                    f"video-search '{keyword}' p{page_num}",
                )
                if not data:
                    logger.warning(f"Search '{keyword}' page {page_num}: API returned None")
                    break

                # Capture search_id from first successful response
                if not search_id:
                    search_id = (
                        data.get("log_pb", {}).get("search_id", "")
                        or data.get("extra", {}).get("search_id", "")
                        or ""
                    )

                raw_items = _get_search_raw_items(data)
                if len(raw_items) == 0:
                    logger.info(f"Search '{keyword}' page {page_num}: empty data, stopping")
                    break

                # Parse items
                page_items = _parse_video_search_results(data)
                all_items.extend(page_items)

                has_more = bool(data.get("has_more", 0))
                next_cursor = data.get("cursor", cursor + 20)

                logger.info(
                    f"Search '{keyword}' page {page_num}: "
                    f"{len(page_items)} items (total {len(all_items)}), "
                    f"cursor {cursor}->{next_cursor}, has_more={has_more}"
                )

                if not has_more:
                    break

                cursor = next_cursor

                # Delay between pages to respect rate limits
                if page_num < _SEARCH_MAX_PAGES:
                    await asyncio.sleep(_SEARCH_PAGE_DELAY)

    except Exception as e:
        logger.error(f"Search pagination failed for '{keyword}': {e}", exc_info=True)

    if all_items:
        result["items"] = all_items
        result["has_more"] = False  # we fetch all available pages
        result["cursor"] = cursor
        logger.info(f"Search '{keyword}' complete: {len(all_items)} total items")
    else:
        # Fallback to Playwright browser search
        logger.warning(f"Search '{keyword}' returned 0 items via API, trying Playwright fallback")
        try:
            from app.services.playwright_search_service import playwright_search
            cookie_str = get_cookie() or ""
            pw_items = await playwright_search(keyword, cookie_str, max_pages=_SEARCH_MAX_PAGES, sort_type=sort_type)
            if pw_items:
                result["items"] = pw_items
                result["has_more"] = False
                logger.info(f"Search '{keyword}' via Playwright: {len(pw_items)} items")
            else:
                logger.warning(f"Search '{keyword}' returned 0 items even with Playwright")
        except Exception as pw_err:
            logger.error(f"Playwright fallback failed for '{keyword}': {pw_err}")

    return result


async def search_videos_stream(
    keyword: str,
    sort_type: int = 0,
    publish_time: int = 0,
    duration: int = 0,
    count: int = 20,
    offset: int = 0,
):
    """Async generator that yields search results page by page.

    Each yield is a dict:
        {"page": int, "items": [...], "total_so_far": int, "has_more": bool, "cursor": int}
    Final yield:
        {"done": True, "total": int}
    """
    headers = _build_search_headers()

    base_params = _build_search_params(keyword, sort_type, publish_time, duration, count)

    total_items = 0
    cursor = offset
    search_id = ""

    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            for page_num in range(1, _SEARCH_MAX_PAGES + 1):
                params = {**base_params, "offset": str(cursor)}
                if search_id:
                    params["search_id"] = search_id

                data = await _search_api_request(
                    client, SEARCH_VIDEO_API, params, headers,
                    f"video-stream '{keyword}' p{page_num}",
                )
                if not data:
                    logger.warning(f"Stream search '{keyword}' p{page_num}: API returned None after retries")
                    if page_num == 1 and total_items == 0:
                        yield {
                            "error": True,
                            "message": "搜索请求失败，可能是 Cookie 过期或被限流，请尝试更新 Cookie",
                        }
                    break

                # Capture search_id from first successful response for pagination
                if not search_id:
                    search_id = (
                        data.get("log_pb", {}).get("search_id", "")
                        or data.get("extra", {}).get("search_id", "")
                        or ""
                    )
                    if search_id:
                        logger.info(f"Stream search '{keyword}': captured search_id={search_id[:20]}...")

                raw_items = _get_search_raw_items(data)
                if len(raw_items) == 0:
                    is_anti_bot = data.get("global_doodle_config") is not None
                    logger.warning(
                        f"Stream search '{keyword}' p{page_num}: empty data "
                        f"(keys={list(data.keys())}, has_more={data.get('has_more')}, "
                        f"anti_bot={is_anti_bot})"
                    )
                    if page_num == 1 and total_items == 0 and is_anti_bot:
                        # ── Fallback to Playwright browser search ──
                        logger.info(f"[Playwright fallback] API blocked for '{keyword}', switching to browser search")
                        yield {
                            "info": True,
                            "message": "API 被限制，正在切换到浏览器搜索模式...",
                        }
                        try:
                            from app.services.playwright_search_service import playwright_search_stream
                            cookie_str = get_cookie() or ""
                            async for pw_page_data in playwright_search_stream(
                                keyword, cookie_str, max_pages=_SEARCH_MAX_PAGES, sort_type=sort_type,
                            ):
                                yield pw_page_data
                            return  # Playwright handled everything including done signal
                        except Exception as pw_err:
                            logger.error(f"[Playwright fallback] Failed: {pw_err}")
                            yield {
                                "error": True,
                                "message": f"浏览器搜索也失败: {pw_err}。请尝试更新 Cookie",
                            }
                    break

                page_items = _parse_video_search_results(data)
                total_items += len(page_items)

                api_has_more = bool(data.get("has_more", 0))
                next_cursor = data.get("cursor", cursor + 20)

                logger.info(
                    f"Stream search '{keyword}' p{page_num}: "
                    f"{len(page_items)} items (total {total_items}), "
                    f"cursor {cursor}->{next_cursor}, has_more={api_has_more}"
                )

                page_payload: Dict[str, Any] = {
                    "page": page_num,
                    "items": page_items,
                    "total_so_far": total_items,
                    "has_more": api_has_more,
                    "cursor": next_cursor,
                }

                # Extract related keywords from first page only (non-invasive)
                if page_num == 1:
                    related_kw = extract_related_keywords_from_search_data(keyword, data)
                    if related_kw:
                        page_payload["related_keywords"] = related_kw

                yield page_payload

                if not api_has_more:
                    break

                cursor = next_cursor
                if page_num < _SEARCH_MAX_PAGES:
                    await asyncio.sleep(_SEARCH_PAGE_DELAY)

    except Exception as e:
        logger.error(f"Stream search pagination failed for '{keyword}': {e}", exc_info=True)

    # Final done signal
    yield {"done": True, "total": total_items}


async def _search_users_api(
    keyword: str, count: int = 20, offset: int = 0,
) -> Dict[str, Any]:
    """Search for users. Tries user API first, falls back to video search."""
    headers = _build_search_headers()
    result: Dict[str, Any] = {"items": [], "has_more": False, "cursor": 0}

    base_params = {
        "keyword": keyword,
        "search_channel": "aweme_user_web",
        "sort_type": "0",
        "publish_time": "0",
        "filter_duration": "0",
        "search_source": "tab_search",
        "query_correct_type": "1",
        "is_filter_search": "0",
        "from_group_id": "",
        "count": str(count),
        "device_platform": "webapp",
        "aid": "6383",
        "version_code": "170400",
        "version_name": "17.4.0",
    }

    try:
        async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
            # Paginate user search until no more results
            all_items: List[Dict[str, Any]] = []
            cursor = offset
            for page_num in range(1, _SEARCH_MAX_PAGES + 1):
                params = {**base_params, "offset": str(cursor)}
                data = await _search_api_request(
                    client, SEARCH_USER_API, params, headers,
                    f"user-search '{keyword}' p{page_num}",
                )
                if not data:
                    break

                items = _parse_user_search_results(data)
                if not items:
                    break

                all_items.extend(items)
                has_more = bool(data.get("has_more", 0))
                next_cursor = data.get("cursor", cursor + count)

                logger.info(f"User search '{keyword}' p{page_num}: {len(items)} items, total {len(all_items)}")

                if not has_more:
                    break
                cursor = next_cursor
                if page_num < _SEARCH_MAX_PAGES:
                    await asyncio.sleep(_SEARCH_PAGE_DELAY)

            if all_items:
                result["items"] = all_items
                result["has_more"] = False
                result["cursor"] = cursor
                return result

            # Fallback to video search if user search returns nothing
            logger.info(f"User search empty for '{keyword}', falling back to video search")
            return await _search_videos_paginated(keyword, 0, 0, 0, count, offset)

    except Exception as e:
        logger.error(f"User search failed for '{keyword}': {e}", exc_info=True)

    return result


def _safe_json(resp: httpx.Response) -> Optional[dict]:
    """Safely parse JSON response."""
    try:
        data = resp.json()
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return None


def _get_search_raw_items(data: dict) -> List[dict]:
    """Extract raw item list from search API response.

    Douyin may return items in different fields depending on the API version:
      - 'data': list of {aweme_info: ...} entries (most common)
      - 'aweme_list': list of aweme objects directly
    """
    raw = data.get("data")
    if isinstance(raw, list) and len(raw) > 0:
        return raw
    raw = data.get("aweme_list")
    if isinstance(raw, list) and len(raw) > 0:
        return raw
    return []


def _parse_general_search_results(data: dict) -> List[Dict[str, Any]]:
    """Parse results from general search API (mixed content)."""
    items = []
    raw_data = _get_search_raw_items(data)

    for entry in raw_data:
        if not isinstance(entry, dict):
            continue
        entry_type = entry.get("type")
        aweme = entry.get("aweme_info", entry.get("aweme_mix_info", {}))
        if not aweme:
            continue

        # Parse as video
        vd = _parse_video_data(aweme)
        if vd:
            _attach_author_to_search_result(vd, aweme)
            vd["_result_type"] = "video"
            items.append(vd)

    return items


def _parse_video_search_results(data: dict) -> List[Dict[str, Any]]:
    """Parse results from video search API."""
    items = []
    raw_data = _get_search_raw_items(data)

    for entry in raw_data:
        if not isinstance(entry, dict):
            continue
        aweme = entry.get("aweme_info", entry)
        vd = _parse_video_data(aweme)
        if vd:
            _attach_author_to_search_result(vd, aweme)
            vd["_result_type"] = "video"
            items.append(vd)

    return items


def _parse_user_search_results(data: dict) -> List[Dict[str, Any]]:
    """Parse results from user search API."""
    items = []
    raw_data = data.get("user_list", [])
    if not isinstance(raw_data, list):
        return items

    for entry in raw_data:
        if not isinstance(entry, dict):
            continue
        user_info = entry.get("user_info", entry)
        if not isinstance(user_info, dict):
            continue
        sec_uid = user_info.get("sec_uid", user_info.get("secUid", ""))
        if not sec_uid:
            continue

        parsed = _parse_user_object(user_info, sec_uid)
        # Extra fields from search
        parsed["custom_verify"] = user_info.get("custom_verify", "")
        parsed["enterprise_verify_reason"] = user_info.get("enterprise_verify_reason", "")
        parsed["_result_type"] = "user"
        items.append(parsed)

    return items


def _attach_author_to_search_result(vd: dict, aweme: dict) -> None:
    """Attach author info from a search result aweme object."""
    author_info = aweme.get("author", aweme.get("authorInfo", {}))
    if not author_info or not isinstance(author_info, dict):
        return
    sec_uid = author_info.get("sec_uid", author_info.get("secUid", ""))
    avatar_url = ""
    for akey in ("avatar_larger", "avatar_thumb", "avatar_medium"):
        av = author_info.get(akey)
        if isinstance(av, dict):
            urls = av.get("url_list", [])
            if urls:
                avatar_url = urls[0]
                break
        elif isinstance(av, str) and av:
            avatar_url = av
            break

    vd["author"] = {
        "sec_uid": sec_uid,
        "nickname": author_info.get("nickname", ""),
        "avatar_url": avatar_url,
        "follower_count": _safe_int(author_info.get("follower_count", 0)),
        "custom_verify": author_info.get("custom_verify", ""),
    }



# ═══════════════════════════════════════════════════════════════════════════
# Comment fetching
# ═══════════════════════════════════════════════════════════════════════════

COMMENT_LIST_API = "https://www.douyin.com/aweme/v1/web/comment/list/"
COMMENT_REPLY_API = "https://www.douyin.com/aweme/v1/web/comment/list/reply/"

_COMMENT_MAX_PAGES = 50  # max pages to fetch (50 * 20 = 1000 comments)
_COMMENT_PAGE_DELAY = 1.5  # seconds between pages
_REPLY_FETCH_MIN_DIGG = 0  # fetch replies for all comments that have replies
_REPLY_MAX_PER_COMMENT = 50  # max replies per comment (paginated)
_REPLY_MAX_COMMENTS = 200  # max comments to fetch replies for
_REPLY_PAGE_DELAY = 0.8  # seconds between reply pages

# User-Agent used for a_bogus signing (must match request headers exactly)
_COMMENT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def _sign_comment_url(base_url: str, params: dict) -> str:
    """Sign a comment API URL with a_bogus parameter using f2 library."""
    try:
        from f2.apps.douyin.utils import ABogusManager
        signed = ABogusManager.model_2_endpoint(
            user_agent=_COMMENT_UA,
            base_endpoint=base_url,
            params=params,
        )
        return signed
    except Exception as e:
        logger.warning(f"a_bogus signing failed: {e}, falling back to unsigned URL")
        query = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{base_url}?{query}"


def _parse_comment(raw: dict) -> Optional[Dict[str, Any]]:
    """Parse a single comment object from Douyin API response."""
    if not isinstance(raw, dict):
        return None

    cid = raw.get("cid", "")
    if not cid:
        return None

    user = raw.get("user", {}) or {}
    avatar_url = ""
    for akey in ("avatar_larger", "avatar_thumb", "avatar_medium"):
        av = user.get(akey)
        if isinstance(av, dict):
            urls = av.get("url_list", [])
            if urls:
                avatar_url = urls[0]
                break
        elif isinstance(av, str) and av:
            avatar_url = av
            break

    # create_time is a Unix timestamp
    create_time = raw.get("create_time", 0)
    ip_location = raw.get("ip_label", "")

    return {
        "comment_id": str(cid),
        "text": raw.get("text", ""),
        "user_nickname": user.get("nickname", ""),
        "user_avatar_url": avatar_url,
        "user_sec_uid": user.get("sec_uid", ""),
        "digg_count": _safe_int(raw.get("digg_count", 0)),
        "reply_count": _safe_int(raw.get("reply_comment_total", 0)),
        "create_time": create_time,
        "ip_location": ip_location,
    }


async def fetch_video_comments(
    aweme_id: str, *, max_pages: int | None = None,
) -> List[Dict[str, Any]]:
    """Fetch top-level comments for a video, with hot replies for popular comments.

    Args:
        aweme_id:  Video ID.
        max_pages: Override the global _COMMENT_MAX_PAGES cap (e.g. 5 for auto-collection).
    """
    effective_max_pages = max_pages or _COMMENT_MAX_PAGES
    headers = _build_headers()
    # Override User-Agent to match the one used for signing
    headers["User-Agent"] = _COMMENT_UA
    headers["Referer"] = f"https://www.douyin.com/video/{aweme_id}"
    all_comments: List[Dict[str, Any]] = []

    base_params = {
        "aweme_id": aweme_id,
        "count": "20",
        "item_type": "0",
        "insert_ids": "",
        "whale_cut_token": "",
        "cut_version": "1",
        "rcFT": "",
        "device_platform": "webapp",
        "aid": "6383",
        "version_code": "170400",
        "version_name": "17.4.0",
    }

    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            cursor = 0
            empty_streak = 0

            for page_num in range(1, effective_max_pages + 1):
                params = {**base_params, "cursor": str(cursor)}

                # Sign the URL with a_bogus
                signed_url = _sign_comment_url(COMMENT_LIST_API, params)

                try:
                    resp = await client.get(signed_url, headers=headers)
                    data = _safe_json(resp)
                except Exception as e:
                    logger.warning(f"Comment fetch p{page_num} failed for {aweme_id}: {e}")
                    empty_streak += 1
                    if empty_streak >= 2:
                        break
                    await asyncio.sleep(_COMMENT_PAGE_DELAY)
                    continue

                if not data:
                    logger.warning(
                        f"Comment fetch {aweme_id} p{page_num}: empty response "
                        f"(body len={len(resp.content) if resp else 0})"
                    )
                    empty_streak += 1
                    if empty_streak >= 2:
                        break
                    await asyncio.sleep(_COMMENT_PAGE_DELAY)
                    continue

                raw_comments = data.get("comments", [])
                if not isinstance(raw_comments, list) or len(raw_comments) == 0:
                    logger.info(f"Comment fetch {aweme_id} p{page_num}: no comments in response")
                    break

                empty_streak = 0
                inline_reply_count = 0

                for raw in raw_comments:
                    parsed = _parse_comment(raw)
                    if parsed:
                        # Extract inline replies from reply_comment field
                        inline_replies = raw.get("reply_comment")
                        if isinstance(inline_replies, list) and len(inline_replies) > 0:
                            replies = []
                            for r in inline_replies:
                                rp = _parse_comment(r)
                                if rp:
                                    replies.append(rp)
                            if replies:
                                parsed["replies"] = replies
                                inline_reply_count += len(replies)

                        all_comments.append(parsed)

                has_more = bool(data.get("has_more", 0))
                next_cursor = data.get("cursor", cursor + 20)

                logger.info(
                    f"Comment fetch {aweme_id} p{page_num}: "
                    f"{len(raw_comments)} comments (total {len(all_comments)}), "
                    f"inline replies: {inline_reply_count}, "
                    f"cursor {cursor}->{next_cursor}, has_more={has_more}"
                )

                if not has_more:
                    break

                cursor = next_cursor
                if page_num < effective_max_pages:
                    await asyncio.sleep(_COMMENT_PAGE_DELAY)

            # Try to fetch additional replies via reply API for comments
            # that have more replies than what was inlined
            comments_needing_more = [
                c for c in all_comments
                if c["reply_count"] > len(c.get("replies", []))
                and c["digg_count"] >= _REPLY_FETCH_MIN_DIGG
            ]

            extra_replies = 0
            for comment in comments_needing_more[:_REPLY_MAX_COMMENTS]:
                replies = await _fetch_comment_replies(
                    client, aweme_id, comment["comment_id"],
                    comment["reply_count"], headers
                )
                if replies:
                    # Merge with existing inline replies (avoid duplicates)
                    existing_ids = {r["comment_id"] for r in comment.get("replies", [])}
                    new_replies = [r for r in replies if r["comment_id"] not in existing_ids]
                    if new_replies:
                        comment.setdefault("replies", []).extend(new_replies)
                        extra_replies += len(new_replies)

            # Count totals
            total_inline = sum(len(c.get("replies", [])) for c in all_comments)
            logger.info(
                f"Comment fetch {aweme_id}: {len(all_comments)} top-level, "
                f"{total_inline} replies total "
                f"(extra from reply API: {extra_replies})"
            )

    except Exception as e:
        logger.error(f"Comment fetch failed for {aweme_id}: {e}", exc_info=True)

    logger.info(f"Comment fetch {aweme_id}: total {len(all_comments)} top-level comments")
    return all_comments


async def _fetch_comment_replies(
    client: httpx.AsyncClient,
    aweme_id: str,
    comment_id: str,
    expected_count: int,
    headers: dict,
) -> List[Dict[str, Any]]:
    """Fetch replies for a single comment with pagination (with a_bogus signing).

    Paginates through all replies up to _REPLY_MAX_PER_COMMENT.
    """
    all_replies: List[Dict[str, Any]] = []
    cursor = 0
    # Determine how many pages we might need
    max_pages = max(1, min((_REPLY_MAX_PER_COMMENT // 20) + 1, 10))

    for page in range(1, max_pages + 1):
        params = {
            "item_id": aweme_id,
            "comment_id": comment_id,
            "cursor": str(cursor),
            "count": "20",
            "item_type": "0",
            "device_platform": "webapp",
            "aid": "6383",
            "version_code": "170400",
            "version_name": "17.4.0",
        }

        try:
            await asyncio.sleep(_REPLY_PAGE_DELAY)
            signed_url = _sign_comment_url(COMMENT_REPLY_API, params)
            resp = await client.get(signed_url, headers=headers)
            data = _safe_json(resp)
            if not data:
                break

            raw_replies = data.get("comments", [])
            if not isinstance(raw_replies, list) or len(raw_replies) == 0:
                break

            for raw in raw_replies:
                parsed = _parse_comment(raw)
                if parsed:
                    all_replies.append(parsed)

            has_more = bool(data.get("has_more", 0))
            next_cursor = data.get("cursor", cursor + 20)

            if not has_more or len(all_replies) >= _REPLY_MAX_PER_COMMENT:
                break

            cursor = next_cursor

        except Exception as e:
            logger.warning(f"Reply fetch p{page} failed for comment {comment_id}: {e}")
            break

    return all_replies[:_REPLY_MAX_PER_COMMENT]


# ---------------------------------------------------------------------------
# Douyin Search Suggestions (autocomplete / related keywords)
# ---------------------------------------------------------------------------

def extract_related_keywords_from_search_data(
    keyword: str, data: dict,
) -> List[str]:
    """Extract related keywords from a video search API response.

    This is called internally from the search stream (first page) so that
    related keywords are harvested without an extra API call.
    """
    related: List[str] = []
    seen: set = set()

    def _add(word: str):
        clean = re.sub(r"<[^>]+>", "", word).strip()
        if clean and clean != keyword and clean not in seen:
            seen.add(clean)
            related.append(clean)

    # Path 1: guide_search_words
    for item in (data.get("guide_search_words", []) or []):
        if isinstance(item, dict):
            w = item.get("word", "") or item.get("keyword", "")
            if w:
                _add(w)
        elif isinstance(item, str):
            _add(item)

    # Path 2: word_list
    for item in (data.get("word_list", []) or []):
        w = item.get("word", "") if isinstance(item, dict) else str(item)
        _add(w)

    # Path 3: extra.search_nil_info.search_word_list
    extra = data.get("extra", {})
    if isinstance(extra, dict):
        nil_info = extra.get("search_nil_info", {})
        if isinstance(nil_info, dict):
            for item in (nil_info.get("search_word_list", []) or []):
                w = item.get("word", "") if isinstance(item, dict) else str(item)
                _add(w)

    # Path 4: backtrace_word_list
    for item in (data.get("backtrace_word_list", []) or []):
        w = item.get("word", "") if isinstance(item, dict) else str(item)
        _add(w)

    # Path 5: Extract hashtags from video descriptions
    raw_items = _get_search_raw_items(data)
    if raw_items:
        hashtag_counts: Dict[str, int] = {}
        for vid in raw_items:
            desc = ""
            if isinstance(vid, dict):
                aweme = vid.get("aweme_info", vid)
                desc = aweme.get("desc", "") if isinstance(aweme, dict) else ""
            for ht in re.findall(r"#([^\s#]+)", desc):
                ht = ht.strip()
                if len(ht) >= 2 and ht != keyword:
                    hashtag_counts[ht] = hashtag_counts.get(ht, 0) + 1
        for ht, cnt in sorted(hashtag_counts.items(), key=lambda x: -x[1]):
            if cnt >= 2:
                _add(ht)

    return related[:15]


async def fetch_search_suggestions(keyword: str) -> Dict[str, Any]:
    """Fetch autocomplete suggestions from Douyin sug API.

    This is a lightweight single-request call (no retries, short timeout)
    designed for real-time autocomplete. Must respond within ~1s.
    """
    headers = _build_search_headers()
    sug_list: List[str] = []
    seen: set = set()

    def _add_word(word: str):
        clean = re.sub(r"<[^>]+>", "", word).strip()
        if clean and clean != keyword and clean not in seen:
            seen.add(clean)
            sug_list.append(clean)

    try:
        sug_params = {
            "keyword": keyword,
            "source": "video_search",
            "count": "10",
            "device_platform": "webapp",
            "aid": "6383",
            "version_code": "170400",
            "version_name": "17.4.0",
        }
        signed_url = _sign_search_url(SEARCH_SUG_API, sug_params)
        async with httpx.AsyncClient(timeout=5, follow_redirects=True) as client:
            resp = await client.get(signed_url, headers=headers)
            if resp.status_code == 200:
                data = _safe_json(resp)
                if data and data.get("status_code", -1) == 0:
                    raw = data.get("data", []) or data.get("sug_list", []) or []
                    if isinstance(raw, list):
                        for item in raw:
                            if isinstance(item, dict):
                                w = item.get("content", "") or item.get("word", "") or item.get("keyword", "")
                                if w:
                                    _add_word(w)
                            elif isinstance(item, str) and item.strip():
                                _add_word(item)
    except Exception as e:
        logger.warning(f"fetch_search_suggestions fast-path error: {e}")

    return {
        "sug_list": sug_list[:15],
        "related_list": [],
    }
