"""多平台移动端视频解析 — 抖音 / 小红书 / 今日头条。

解析策略：访问移动端分享页面 → 提取嵌入的 JSON 数据 → 获取无水印视频地址。
这种方式不走 API 接口，不需要签名，反爬概率远低于 API 方式。

三个平台的核心解析方法：
- 抖音：iesdouyin.com/share/video/{vid}/ → _ROUTER_DATA
- 小红书：xiaohongshu.com/discovery/item/{nid} → __INITIAL_STATE__
- 头条：m.toutiao.com/i{cid}/info/ → JSON API + 抖音同步页面
"""

from __future__ import annotations

import json
import logging
import re
import urllib.parse
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

import httpx

logger = logging.getLogger(__name__)

# ── 常量 ──────────────────────────────────────────────────────────────────

_TIMEOUT_SHORT = 6
_TIMEOUT_NORMAL = 12

_UA_MOBILE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1"
)
_UA_PC = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_DOUYIN_SHARE_DOMAINS = [
    "https://www.iesdouyin.com",
    "https://www.douyin.com",
    "https://v.douyin.com",
]

_TOUTIAO_MOBILE_APIS = [
    "https://m.toutiao.com/i{cid}/info/",
    "https://www.toutiao.com/i{cid}/info/",
    "https://m.365yg.com/i{cid}/info/",
]


# ── 数据结构 ──────────────────────────────────────────────────────────────

@dataclass
class ParseResult:
    """多平台解析结果。"""

    platform: str = ""
    author: str = ""
    title: str = ""
    desc: str = ""
    cover_url: str = ""
    video_url: str = ""            # 无水印视频地址（视频类型）
    image_urls: List[str] = field(default_factory=list)  # 图集地址
    content_type: str = "video"    # video / image
    duration: int = 0              # 秒
    subtitle_url: str = ""         # 字幕文件URL
    # 统计数据
    play_count: int = 0
    digg_count: int = 0
    comment_count: int = 0
    collect_count: int = 0
    share_count: int = 0
    create_time: int = 0
    # 调试
    success: bool = False
    error: str = ""

    def to_detail_dict(self) -> Dict[str, Any]:
        """转换为与 crawler.fetch_video_detail 兼容的字典格式。"""
        return {
            "desc": self.desc or self.title,
            "video_url": self.video_url,
            "cover_url": self.cover_url,
            "subtitle_url": self.subtitle_url,
            "digg_count": self.digg_count,
            "comment_count": self.comment_count,
            "share_count": self.share_count,
            "collect_count": self.collect_count,
            "play_count": self.play_count,
        }


# ── 公开接口 ──────────────────────────────────────────────────────────────

def detect_platform(url: str) -> str:
    """根据 URL 识别平台。"""
    u = url.lower()
    if any(k in u for k in ("douyin.com", "iesdouyin.com", "amemv.com", "aweme")):
        return "douyin"
    if any(k in u for k in ("xiaohongshu.com", "xhslink.com", "xhs.cn")):
        return "xiaohongshu"
    if any(k in u for k in ("toutiao.com", "snssdk.com", "toutiaocdn", "ixigua.com", "365yg.com")):
        return "toutiao"
    return "unknown"


def extract_url_from_text(text: str) -> str:
    """从分享文本中提取第一个 URL。"""
    match = re.search(r'https?://[^\s<>"\'\]）]+', text)
    if not match:
        return text.strip()
    return match.group(0).rstrip(",.;:!?，。；：！？）)")


async def parse_share_url(url: str, *, xhs_cookie: str = "") -> ParseResult:
    """统一入口：解析分享链接，返回视频/图片信息。

    Args:
        url:        分享链接或分享文本中提取的URL
        xhs_cookie: 小红书Cookie（可选，提升解析成功率）
    """
    url = extract_url_from_text(url)
    plat = detect_platform(url)

    if plat == "douyin":
        return await _parse_douyin(url)
    elif plat == "xiaohongshu":
        return await _parse_xiaohongshu(url, xhs_cookie=xhs_cookie)
    elif plat == "toutiao":
        return await _parse_toutiao(url)
    else:
        return ParseResult(platform=plat, error=f"暂不支持该平台: {plat}")


# ── 抖音解析 ──────────────────────────────────────────────────────────────

def _extract_douyin_id(url: str) -> Optional[str]:
    """从 URL 中提取抖音视频 ID。"""
    patterns = [
        r"/video/(\d+)",
        r"/note/(\d+)",
        r"modal_id=(\d+)",
        r"/v/(\d+)",
        r"item_ids=(\d+)",
        r"aweme.*?id=(\d+)",
        r"/share/video/(\d+)",
        r"/(\d{19})",
    ]
    for p in patterns:
        m = re.search(p, url)
        if m:
            return m.group(1)
    return None


async def _parse_douyin(url: str) -> ParseResult:
    """抖音移动端分享页解析。"""
    try:
        # 第1步：解析短链接，获取真实URL和视频ID
        async with httpx.AsyncClient(
            timeout=_TIMEOUT_NORMAL,
            follow_redirects=True,
            verify=False,
        ) as client:
            resp = await client.get(url, headers={
                "User-Agent": _UA_MOBILE,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            })
            real_url = str(resp.url)

        vid = _extract_douyin_id(real_url) or _extract_douyin_id(url)
        if not vid:
            return ParseResult(platform="douyin", error="无法提取抖音视频ID")

        # 第2步：访问移动端分享页，解析 _ROUTER_DATA
        for domain in _DOUYIN_SHARE_DOMAINS:
            try:
                result = await _parse_douyin_share_page(domain, vid)
                if result and result.success:
                    return result
            except Exception as e:
                logger.debug(f"抖音分享页解析失败 ({domain}): {e}")
                continue

        return ParseResult(platform="douyin", error="所有分享页域名解析失败")
    except Exception as e:
        logger.error(f"抖音解析异常: {e}")
        return ParseResult(platform="douyin", error=str(e))


async def _parse_douyin_share_page(domain: str, vid: str) -> Optional[ParseResult]:
    """解析单个抖音分享页面。"""
    async with httpx.AsyncClient(
        timeout=_TIMEOUT_NORMAL,
        follow_redirects=True,
        verify=False,
    ) as client:
        resp = await client.get(
            f"{domain}/share/video/{vid}/",
            headers={
                "User-Agent": _UA_MOBILE,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "zh-CN,zh;q=0.9",
            },
        )

    html = resp.text
    match = re.search(r'_ROUTER_DATA\s*=\s*(\{.+?\})\s*;?\s*</script>', html, re.DOTALL)
    if not match:
        return None

    data = json.loads(match.group(1).replace("undefined", "null"))

    # 遍历 loaderData 找到视频条目
    for v in (data.get("loaderData") or {}).values():
        if not isinstance(v, dict):
            continue
        item_list = (v.get("videoInfoRes") or {}).get("item_list") or []
        if not item_list:
            continue

        item = item_list[0]
        video = item.get("video") or {}
        stats = item.get("statistics") or {}

        # 提取视频URL（优先高码率）
        all_urls: List[str] = []
        bit_rates = video.get("bit_rate") or []
        if isinstance(bit_rates, list):
            sorted_br = sorted(bit_rates, key=lambda x: x.get("bit_rate", 0), reverse=True)
            for br in sorted_br:
                play_addr = br.get("play_addr") or {}
                all_urls.extend(play_addr.get("url_list") or [])

        # download_addr 通常是无水印地址
        dl_addr = video.get("download_addr") or {}
        all_urls.extend(dl_addr.get("url_list") or [])

        play_addr = video.get("play_addr") or {}
        all_urls.extend(play_addr.get("url_list") or [])

        # 选择最佳URL
        video_url = _select_best_douyin_url(all_urls)

        # 检查图集
        images: List[str] = []
        for img in (item.get("images") or []):
            img_urls = img.get("url_list") or []
            if img_urls:
                images.append(img_urls[0])

        is_image = len(images) > 0
        cover = ""
        if images:
            cover = images[0]
        else:
            cover_info = video.get("cover") or {}
            cover_urls = cover_info.get("url_list") or []
            cover = cover_urls[0] if cover_urls else ""

        duration = 0
        if not is_image and video.get("duration"):
            dur = video["duration"]
            duration = dur // 1000 if dur > 10000 else dur

        # 提取字幕URL
        subtitle_url = _extract_douyin_subtitle(video, item)

        return ParseResult(
            platform="douyin",
            success=True,
            author=_safe_get(item, "author", "nickname") or "",
            title=item.get("desc") or "",
            desc=item.get("desc") or "",
            cover_url=cover,
            video_url="" if is_image else video_url,
            image_urls=images if is_image else [],
            content_type="image" if is_image else "video",
            duration=duration,
            subtitle_url=subtitle_url,
            digg_count=_safe_int(stats.get("digg_count")),
            comment_count=_safe_int(stats.get("comment_count")),
            share_count=_safe_int(stats.get("share_count")),
            collect_count=_safe_int(stats.get("collect_count")),
            play_count=_safe_int(stats.get("play_count")),
            create_time=_safe_int(item.get("create_time")),
        )

    return None


def _select_best_douyin_url(urls: List[str]) -> str:
    """从候选URL列表中选择最优的无水印视频地址。"""
    if not urls:
        return ""

    # 将 playwm 替换为 play（去水印）
    cleaned = [u.replace("/playwm/", "/play/").replace("playwm", "play") for u in urls if u]
    if not cleaned:
        return ""

    # 优先 douyinvod.com CDN
    for u in cleaned:
        if "douyinvod.com" in u:
            return u

    # 避免 aweme/v1/play 短链（可能有 Referer 校验）
    for u in cleaned:
        if "/aweme/v1/play/" not in u and "aweme.snssdk.com" not in u:
            return u

    return cleaned[0]


def _extract_douyin_subtitle(video: dict, item: dict) -> str:
    """从抖音视频数据中提取字幕URL。"""
    # video.subtitle
    subtitle = video.get("subtitle")
    if isinstance(subtitle, list):
        for s in subtitle:
            if isinstance(s, dict) and s.get("url"):
                return s["url"]
    elif isinstance(subtitle, dict) and subtitle.get("url"):
        return subtitle["url"]

    # caption_infos
    for cap in (item.get("caption_infos") or []):
        if isinstance(cap, dict) and cap.get("url"):
            return cap["url"]

    # interaction_stickers (自动字幕)
    for sticker in (item.get("interaction_stickers") or []):
        if isinstance(sticker, dict) and sticker.get("type") == 0:
            attr_str = sticker.get("attr", "")
            if isinstance(attr_str, str) and attr_str:
                try:
                    attr = json.loads(attr_str)
                    items = attr if isinstance(attr, list) else [attr]
                    for a in items:
                        if isinstance(a, dict):
                            u = a.get("url") or a.get("ssml_url") or ""
                            if u:
                                return u
                except Exception:
                    pass

    return ""


# ── 小红书解析 ────────────────────────────────────────────────────────────

def _extract_xhs_id(url: str) -> Optional[str]:
    """从 URL 中提取小红书笔记 ID。"""
    patterns = [
        r"/explore/([a-zA-Z0-9]+)",
        r"/item/([a-zA-Z0-9]+)",
        r"/discovery/item/([a-zA-Z0-9]+)",
        r"xhslink\.com/([a-zA-Z0-9]+)",
    ]
    for p in patterns:
        m = re.search(p, url)
        if m:
            return m.group(1)
    return None


async def _parse_xiaohongshu(url: str, *, xhs_cookie: str = "") -> ParseResult:
    """小红书笔记解析。"""
    try:
        # 第1步：解析短链接
        async with httpx.AsyncClient(
            timeout=_TIMEOUT_NORMAL,
            follow_redirects=True,
            verify=False,
        ) as client:
            resp = await client.get(url, headers={"User-Agent": _UA_MOBILE})
            real_url = str(resp.url)

        nid = _extract_xhs_id(real_url) or _extract_xhs_id(url)
        if not nid:
            return ParseResult(platform="xiaohongshu", error="无法提取小红书笔记ID")

        # 第2步：使用原始URL（含 xsec_token）或构造标准URL
        target_url = real_url if "xsec_token=" in real_url else f"https://www.xiaohongshu.com/discovery/item/{nid}"

        headers: Dict[str, str] = {
            "User-Agent": _UA_PC,
            "Referer": "https://www.xiaohongshu.com/",
        }
        if xhs_cookie:
            headers["Cookie"] = xhs_cookie

        async with httpx.AsyncClient(
            timeout=_TIMEOUT_NORMAL,
            follow_redirects=True,
            verify=False,
        ) as client:
            resp = await client.get(target_url, headers=headers)

        html = resp.text
        if "/404" in html or "/404" in str(resp.url):
            return ParseResult(platform="xiaohongshu", error="笔记不存在或已删除")

        match = re.search(r'__INITIAL_STATE__=(.+?)</script>', html)
        if not match:
            return ParseResult(platform="xiaohongshu", error="页面数据解析失败")

        data = json.loads(match.group(1).replace("undefined", "null"))

        # 查找笔记数据
        note = None
        note_map = (data.get("note") or {}).get("noteDetailMap") or {}
        for k, v in note_map.items():
            if k != "null" and isinstance(v, dict) and v.get("note"):
                note = v["note"]
                break

        if not note:
            return ParseResult(platform="xiaohongshu", error="未找到笔记数据")

        note_type = note.get("type") or "normal"
        interact = note.get("interactInfo") or {}
        duration = 0
        video_url = ""
        images: List[str] = []

        if note_type == "video":
            video = note.get("video") or {}
            dur = video.get("duration") or 0
            duration = dur // 1000 if dur > 10000 else dur

            # 提取视频流（优先H265高清）
            stream = (video.get("media") or {}).get("stream") or {}
            for codec in ("h265", "h264"):
                codec_list = stream.get(codec) or []
                if codec_list and isinstance(codec_list, list):
                    master = codec_list[0].get("masterUrl") or ""
                    if master:
                        video_url = master
                        break

            if not video_url:
                video_url = video.get("url") or ""
        else:
            note_type = "image"
            for img in (note.get("imageList") or []):
                u = img.get("urlPre") or img.get("urlDefault") or img.get("url") or ""
                if u:
                    images.append(u)

        # 标题 + 标签
        title = note.get("title") or ""
        tags = [f"#{t['name']}" for t in (note.get("tagList") or []) if isinstance(t, dict) and t.get("name")]
        if tags:
            title = f"{title} {' '.join(tags)}"

        cover = ""
        image_list = note.get("imageList") or []
        if image_list:
            cover = image_list[0].get("urlDefault") or image_list[0].get("urlPre") or ""

        return ParseResult(
            platform="xiaohongshu",
            success=True,
            author=_safe_get(note, "user", "nickname") or "",
            title=title,
            desc=note.get("desc") or "",
            cover_url=cover,
            video_url=video_url if note_type == "video" else "",
            image_urls=images if note_type == "image" else [],
            content_type=note_type,
            duration=duration,
            digg_count=_safe_int(interact.get("likedCount") or interact.get("like_count")),
            comment_count=_safe_int(interact.get("commentCount") or interact.get("comment_count")),
            collect_count=_safe_int(interact.get("collectedCount") or interact.get("collect_count")),
            share_count=_safe_int(interact.get("shareCount") or interact.get("share_count")),
            create_time=_safe_int(note.get("time") or note.get("createTime")),
        )
    except Exception as e:
        logger.error(f"小红书解析异常: {e}")
        return ParseResult(platform="xiaohongshu", error=str(e))


# ── 今日头条解析 ──────────────────────────────────────────────────────────

def _extract_toutiao_id(url: str) -> Optional[str]:
    """从 URL 中提取头条内容 ID。"""
    patterns = [
        r"/video/(\d+)",
        r"/article/(\d+)",
        r"item_id=(\d+)",
        r"group_id=(\d+)",
        r"/i(\d{19})",
        r"/(\d{19})",
        r"video_id=(\d+)",
        r"content_id=(\d+)",
    ]
    for p in patterns:
        m = re.search(p, url)
        if m:
            return m.group(1)
    return None


async def _parse_toutiao(url: str) -> ParseResult:
    """今日头条解析。"""
    try:
        # 第1步：解析短链接，检查是否跳转到抖音
        async with httpx.AsyncClient(
            timeout=_TIMEOUT_NORMAL,
            follow_redirects=True,
            verify=False,
        ) as client:
            resp = await client.get(url, headers={
                "User-Agent": _UA_MOBILE,
                "Accept": "text/html,application/xhtml+xml",
            })
            real_url = str(resp.url).lower()

        # 如果跳转到了抖音，走抖音解析
        if any(k in real_url for k in ("douyin", "iesdouyin", "amemv", "aweme")):
            result = await _parse_douyin(str(resp.url))
            result.platform = "toutiao"  # 保持原始平台标识
            return result

        cid = _extract_toutiao_id(str(resp.url)) or _extract_toutiao_id(url)
        if not cid:
            return ParseResult(platform="toutiao", error="无法提取头条内容ID")

        # 尝试多种方式解析
        # 方式1：头条移动API
        result = await _parse_toutiao_mobile_api(cid)
        if result and result.success:
            return result

        # 方式2：抖音同步页面（头条视频ID可能就是抖音ID）
        result = await _parse_toutiao_douyin_sync(cid)
        if result and result.success:
            return result

        # 方式3：Playwright 浏览器渲染（头条API需要JS生成Cookie）
        result = await _parse_toutiao_playwright(str(resp.url), cid)
        if result and result.success:
            return result

        return ParseResult(platform="toutiao", error="头条视频解析失败")
    except Exception as e:
        logger.error(f"头条解析异常: {e}")
        return ParseResult(platform="toutiao", error=str(e))


async def _parse_toutiao_mobile_api(cid: str) -> Optional[ParseResult]:
    """通过头条移动端 API 获取视频信息。"""
    for api_tpl in _TOUTIAO_MOBILE_APIS:
        api_url = api_tpl.format(cid=cid)
        try:
            async with httpx.AsyncClient(
                timeout=_TIMEOUT_NORMAL,
                follow_redirects=True,
                verify=False,
            ) as client:
                resp = await client.get(api_url, headers={
                    "User-Agent": _UA_MOBILE,
                    "Referer": "https://m.toutiao.com/",
                    "Accept": "application/json",
                })

            data = resp.json()
            if not data.get("success") or not data.get("data"):
                continue

            info = data["data"]
            video_url = ""

            # 从 video_play_info 提取
            vpi = info.get("video_play_info") or {}
            video_list = vpi.get("video_list") or {}
            for quality in ("video_3", "video_2", "video_1"):
                item = video_list.get(quality) or {}
                main_url = item.get("main_url") or ""
                if main_url:
                    try:
                        import base64
                        video_url = base64.b64decode(main_url).decode()
                    except Exception:
                        video_url = main_url
                    break

            # 备选：直接字段
            if not video_url:
                video_url = (
                    _safe_get(info, "video", "play_addr", "url_list", 0)
                    or _safe_get(info, "video", "download_addr", "url_list", 0)
                    or info.get("video_url") or ""
                )

            # 备选：通过 video_id + snssdk API 获取播放地址
            if not video_url and info.get("video_id"):
                logger.info(f"头条API无直接视频地址，尝试snssdk (video_id={info['video_id']})")
                video_url = await _fetch_toutiao_video_by_vid(info["video_id"])

            if not video_url:
                continue

            return ParseResult(
                platform="toutiao",
                success=True,
                author=info.get("source") or "",
                title=info.get("title") or "",
                desc=info.get("title") or "",
                cover_url=info.get("poster_url") or "",
                video_url=video_url,
                duration=_safe_int(info.get("video_duration")),
                digg_count=_safe_int(info.get("digg_count") or info.get("like_count")),
                comment_count=_safe_int(info.get("comment_count")),
                collect_count=_safe_int(info.get("collect_count")),
                share_count=_safe_int(info.get("share_count") or info.get("forward_count")),
                create_time=_normalize_timestamp(
                    info.get("behot_time") or info.get("publish_time") or info.get("create_time") or 0
                ),
            )
        except Exception as e:
            logger.warning(f"头条API {api_url} 异常: {e}", exc_info=True)
            continue

    return None


async def _fetch_toutiao_video_by_vid(video_id: str) -> str:
    """通过 snssdk API 根据 video_id 获取头条视频播放地址。"""
    import base64
    apis = [
        f"https://i.snssdk.com/video/urls/1/toutiao/mp4/{video_id}?r=17235",
        f"https://ib.snssdk.com/video/urls/v/1/toutiao/mp4/{video_id}",
        f"https://is.snssdk.com/video/urls/v/1/toutiao/mp4/{video_id}",
    ]
    for api_url in apis:
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT_NORMAL, verify=False) as client:
                resp = await client.get(api_url)
            data = resp.json()
            video_list = (data.get("data") or {}).get("video_list") or {}
            for quality in ("video_3", "video_2", "video_1"):
                item = video_list.get(quality) or {}
                main_url = item.get("main_url") or ""
                if main_url:
                    try:
                        decoded = base64.b64decode(main_url).decode()
                        logger.info(f"snssdk获取到头条视频地址 ({quality}): {decoded[:80]}...")
                        return decoded
                    except Exception:
                        return main_url
        except Exception as e:
            logger.warning(f"snssdk API {api_url[:50]}... 失败: {e}")
            continue
    return ""


async def _parse_toutiao_playwright(url: str, cid: str) -> Optional[ParseResult]:
    """用 Playwright 浏览器渲染头条页面，拦截 API 响应获取视频信息。

    头条 /info/ API 需要 JS 执行才能生成有效 Cookie，纯 HTTP 请求无法获取数据。
    通过 Playwright 打开页面，浏览器自动处理 Cookie 和反爬，然后在页面内请求 API。
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        logger.debug("playwright 未安装，跳过头条浏览器渲染")
        return None

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            )
            context = await browser.new_context(
                user_agent=_UA_MOBILE,
                viewport={"width": 390, "height": 844},
                is_mobile=True,
                has_touch=True,
                locale="zh-CN",
            )
            page = await context.new_page()
            await page.add_init_script(
                'Object.defineProperty(navigator, "webdriver", { get: () => undefined });'
            )

            # 收集 API 响应中的视频信息
            api_data: Dict[str, Any] = {}

            async def _on_response(response):
                try:
                    ct = response.headers.get("content-type", "")
                    if "json" not in ct or response.status != 200:
                        return
                    resp_url = response.url
                    # 捕获 /info/ API 或包含视频信息的 API
                    if "/info/" in resp_url:
                        data = await response.json()
                        if data.get("success") and data.get("data"):
                            api_data["info"] = data["data"]
                except Exception:
                    pass

            page.on("response", _on_response)

            try:
                await page.goto(url, timeout=20000)
            except Exception:
                pass  # 超时也继续，可能已加载了关键资源

            # 等待 JS 执行完成
            import asyncio as _aio
            await _aio.sleep(3)

            # 如果自动捕获没有拿到数据，手动在页面上下文中请求 API
            if not api_data.get("info"):
                try:
                    result = await page.evaluate(f"""
                        async () => {{
                            try {{
                                const r = await fetch('/i{cid}/info/', {{credentials: 'include'}});
                                return await r.json();
                            }} catch(e) {{
                                return null;
                            }}
                        }}
                    """)
                    if result and result.get("success") and result.get("data"):
                        api_data["info"] = result["data"]
                except Exception:
                    pass

            # 还是没拿到 API 数据，尝试从 DOM 提取视频源
            if not api_data.get("info"):
                try:
                    video_src = await page.evaluate("""
                        () => {
                            const v = document.querySelector('video');
                            return v ? (v.src || v.currentSrc || '') : '';
                        }
                    """)
                    if video_src:
                        title = await page.title() or ""
                        api_data["dom"] = {"video_url": video_src, "title": title}
                except Exception:
                    pass

            await browser.close()

            # 解析获取到的数据
            info = api_data.get("info")
            if info:
                import base64
                video_url = ""
                vpi = info.get("video_play_info") or {}
                video_list = vpi.get("video_list") or {}
                for quality in ("video_3", "video_2", "video_1"):
                    item = video_list.get(quality) or {}
                    main_url = item.get("main_url") or ""
                    if main_url:
                        try:
                            video_url = base64.b64decode(main_url).decode()
                        except Exception:
                            video_url = main_url
                        break

                if not video_url and info.get("video_id"):
                    video_url = await _fetch_toutiao_video_by_vid(info["video_id"])

                if video_url:
                    logger.info(f"Playwright成功获取头条视频: {info.get('title', '')[:40]}")
                    return ParseResult(
                        platform="toutiao",
                        success=True,
                        author=info.get("source") or "",
                        title=info.get("title") or "",
                        desc=info.get("title") or "",
                        cover_url=info.get("poster_url") or "",
                        video_url=video_url,
                        duration=_safe_int(info.get("video_duration")),
                        digg_count=_safe_int(info.get("digg_count") or info.get("like_count")),
                        comment_count=_safe_int(info.get("comment_count")),
                        collect_count=_safe_int(info.get("collect_count")),
                        share_count=_safe_int(info.get("share_count") or info.get("forward_count")),
                        create_time=_normalize_timestamp(
                            info.get("behot_time") or info.get("publish_time") or info.get("create_time") or 0
                        ),
                    )

            # DOM 提取兜底
            dom = api_data.get("dom")
            if dom and dom.get("video_url"):
                return ParseResult(
                    platform="toutiao",
                    success=True,
                    title=dom.get("title") or "",
                    desc=dom.get("title") or "",
                    video_url=dom["video_url"],
                )

        return None
    except Exception as e:
        logger.warning(f"Playwright头条解析失败: {e}")
        return None


async def _parse_toutiao_douyin_sync(cid: str) -> Optional[ParseResult]:
    """尝试用抖音分享页解析头条视频（ID可能通用）。"""
    for domain in _DOUYIN_SHARE_DOMAINS[:2]:  # 只尝试前两个域名
        try:
            result = await _parse_douyin_share_page(domain, cid)
            if result and result.success:
                result.platform = "toutiao"
                return result
        except Exception:
            continue
    return None


# ── 工具函数 ──────────────────────────────────────────────────────────────

def _safe_int(val: Any) -> int:
    """安全转整数。"""
    if val is None:
        return 0
    try:
        return int(val)
    except (ValueError, TypeError):
        return 0


def _safe_get(data: Any, *keys: Any) -> Any:
    """安全的多级字典取值。"""
    current = data
    for k in keys:
        if isinstance(current, dict):
            current = current.get(k)
        elif isinstance(current, (list, tuple)) and isinstance(k, int) and 0 <= k < len(current):
            current = current[k]
        else:
            return None
    return current


def _normalize_timestamp(ts: Any) -> int:
    """标准化时间戳为秒级。"""
    ts = _safe_int(ts)
    if ts > 10000000000:
        return ts // 1000
    return ts
