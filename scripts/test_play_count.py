"""
Diagnostic script: Test play_count retrieval from Douyin.

Three independent paths are tested:
  Path A — POST /aweme/v2/web/aweme/stats/   (F2 library's stats endpoint)
  Path B — GET  /aweme/v1/web/aweme/post/     (author post list — contains play_count)
  Path C — SSR  RENDER_DATA from video page    (server-rendered JSON in HTML)

This script is STANDALONE — it does NOT modify any project code.
It reads the cookie from the project's cookie.json and uses f2 for signing.

Usage:
    python scripts/test_play_count.py                    # auto-search for test videos
    python scripts/test_play_count.py 7456789012345      # test specific aweme_id(s)
"""

import asyncio
import json
import os
import re
import sys
import time
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple

import httpx

# ── Project cookie ──────────────────────────────────────────────

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COOKIE_FILE = os.path.join(PROJECT_ROOT, "backend", "data", "db", "cookie.json")

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

API_HEADERS = {
    "User-Agent": UA,
    "Referer": "https://www.douyin.com/",
    "Accept": "application/json, text/plain, */*",
}


def load_cookie() -> str:
    try:
        with open(COOKIE_FILE) as f:
            return json.load(f).get("cookie", "")
    except Exception as e:
        print(f"[WARN] Cannot load cookie: {e}")
        return ""


def headers_with_cookie(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    h = dict(API_HEADERS)
    cookie = load_cookie()
    if cookie:
        h["Cookie"] = cookie
    if extra:
        h.update(extra)
    return h


def sign_url(base_url: str, params: dict) -> str:
    """Sign URL with a_bogus via f2 library. Falls back to unsigned."""
    try:
        from f2.apps.douyin.utils import ABogusManager
        return ABogusManager.model_2_endpoint(
            user_agent=UA,
            base_endpoint=base_url,
            params=params,
        )
    except Exception as e:
        print(f"  [WARN] a_bogus signing failed: {e}")
        qs = urllib.parse.urlencode(params)
        return f"{base_url}?{qs}"


# ── Path A: v2/web/aweme/stats/ ────────────────────────────────

async def test_path_a(client: httpx.AsyncClient, aweme_ids: List[str]) -> Dict[str, Any]:
    """POST to the stats endpoint discovered in F2 library."""
    url = "https://www.douyin.com/aweme/v2/web/aweme/stats/"
    results: Dict[str, Any] = {}

    for aweme_id in aweme_ids:
        print(f"\n  [A] Testing aweme_id={aweme_id} ...")
        try:
            payload = {"aweme_id": aweme_id}
            params = {
                "device_platform": "webapp",
                "aid": "6383",
                "channel": "channel_pc_web",
                "version_code": "170400",
                "version_name": "17.4.0",
                "cookie_enabled": "true",
                "browser_language": "zh-CN",
                "browser_platform": "MacIntel",
                "browser_name": "Chrome",
                "browser_version": "131.0.0.0",
            }
            signed = sign_url(url, params)
            h = headers_with_cookie({
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": f"https://www.douyin.com/video/{aweme_id}",
            })
            resp = await client.post(signed, data=payload, headers=h)
            print(f"      HTTP {resp.status_code}")
            if resp.status_code == 200:
                data = resp.json()
                print(f"      Response keys: {list(data.keys())}")
                results[aweme_id] = {
                    "status": resp.status_code,
                    "data": data,
                    "play_count": _extract_nested(data, "play_count"),
                }
            else:
                results[aweme_id] = {"status": resp.status_code, "body": resp.text[:300]}
        except Exception as e:
            results[aweme_id] = {"error": str(e)}
            print(f"      ERROR: {e}")

    return results


# ── Path B: v1/web/aweme/post/ (author video list) ─────────────

async def test_path_b(client: httpx.AsyncClient, sec_uid: str) -> Dict[str, Any]:
    """GET author's post list — each item typically includes play_count."""
    url = "https://www.douyin.com/aweme/v1/web/aweme/post/"
    params = {
        "sec_user_id": sec_uid,
        "count": "5",
        "max_cursor": "0",
        "device_platform": "webapp",
        "aid": "6383",
        "version_code": "170400",
        "version_name": "17.4.0",
        "cookie_enabled": "true",
        "browser_language": "zh-CN",
        "browser_platform": "MacIntel",
    }
    print(f"\n  [B] Testing author post list for sec_uid={sec_uid[:30]}...")
    try:
        signed = sign_url(url, params)
        h = headers_with_cookie({"Referer": "https://www.douyin.com/"})
        resp = await client.get(signed, headers=h)
        print(f"      HTTP {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            aweme_list = data.get("aweme_list", [])
            print(f"      Got {len(aweme_list)} videos")
            video_stats = []
            for item in aweme_list[:5]:
                stats = item.get("statistics", item.get("stats", {}))
                vid = item.get("aweme_id", "?")
                desc = (item.get("desc", "") or "")[:40]
                pc = stats.get("play_count", stats.get("playCount", "N/A"))
                dc = stats.get("digg_count", stats.get("diggCount", "N/A"))
                cc = stats.get("comment_count", stats.get("commentCount", "N/A"))
                video_stats.append({
                    "aweme_id": vid, "desc": desc,
                    "play_count": pc, "digg_count": dc, "comment_count": cc,
                })
                print(f"      [{vid}] play={pc}  digg={dc}  comment={cc}  {desc}")
            return {"status": resp.status_code, "videos": video_stats}
        else:
            return {"status": resp.status_code, "body": resp.text[:300]}
    except Exception as e:
        print(f"      ERROR: {e}")
        return {"error": str(e)}


# ── Path C: SSR RENDER_DATA ─────────────────────────────────────

async def test_path_c(client: httpx.AsyncClient, aweme_ids: List[str]) -> Dict[str, Any]:
    """Fetch video page HTML and parse RENDER_DATA for play_count."""
    results: Dict[str, Any] = {}
    for aweme_id in aweme_ids:
        print(f"\n  [C] Testing SSR page for aweme_id={aweme_id} ...")
        try:
            url = f"https://www.douyin.com/video/{aweme_id}"
            h = headers_with_cookie({"Referer": "https://www.douyin.com/"})
            h["Accept"] = "text/html,application/xhtml+xml"
            resp = await client.get(url, headers=h)
            print(f"      HTTP {resp.status_code}  body_len={len(resp.text)}")

            html = resp.text
            match = re.search(
                r'<script\s+id="RENDER_DATA"\s+type="application/json">(.*?)</script>',
                html,
                re.DOTALL,
            )
            if match:
                raw = urllib.parse.unquote(match.group(1))
                render_data = json.loads(raw)
                play_count = _deep_find_key(render_data, "play_count")
                playCount = _deep_find_key(render_data, "playCount")
                print(f"      RENDER_DATA found — play_count={play_count}, playCount={playCount}")

                stats_block = _deep_find_key(render_data, "statistics")
                if stats_block and isinstance(stats_block, dict):
                    print(f"      statistics block: {json.dumps(stats_block, ensure_ascii=False)}")

                results[aweme_id] = {
                    "status": resp.status_code,
                    "render_data_found": True,
                    "play_count": play_count,
                    "playCount": playCount,
                    "statistics": stats_block,
                }
            else:
                has_render = "RENDER_DATA" in html
                print(f"      RENDER_DATA tag present: {has_render}")
                results[aweme_id] = {
                    "status": resp.status_code,
                    "render_data_found": False,
                    "has_render_tag": has_render,
                }
        except Exception as e:
            results[aweme_id] = {"error": str(e)}
            print(f"      ERROR: {e}")

    return results


# ── Path D: v1/web/aweme/detail/ (single video detail) ─────────

async def test_path_d(client: httpx.AsyncClient, aweme_ids: List[str]) -> Dict[str, Any]:
    """GET single video detail — the current system's approach."""
    url = "https://www.douyin.com/aweme/v1/web/aweme/detail/"
    results: Dict[str, Any] = {}
    for aweme_id in aweme_ids:
        print(f"\n  [D] Testing detail API for aweme_id={aweme_id} ...")
        try:
            params = {
                "aweme_id": aweme_id,
                "device_platform": "webapp",
                "aid": "6383",
                "version_code": "170400",
                "version_name": "17.4.0",
            }
            signed = sign_url(url, params)
            h = headers_with_cookie({"Referer": f"https://www.douyin.com/video/{aweme_id}"})
            resp = await client.get(signed, headers=h)
            print(f"      HTTP {resp.status_code}")
            if resp.status_code == 200:
                data = resp.json()
                item = data.get("aweme_detail", {})
                stats = item.get("statistics", {})
                pc = stats.get("play_count", stats.get("playCount", "N/A"))
                dc = stats.get("digg_count", "N/A")
                cc = stats.get("comment_count", "N/A")
                sc = stats.get("share_count", "N/A")
                desc = (item.get("desc", "") or "")[:50]
                print(f"      play={pc}  digg={dc}  comment={cc}  share={sc}")
                print(f"      desc: {desc}")
                results[aweme_id] = {
                    "status": resp.status_code,
                    "play_count": pc,
                    "digg_count": dc,
                    "comment_count": cc,
                    "share_count": sc,
                    "desc": desc,
                    "all_stats_keys": list(stats.keys()),
                }
            else:
                results[aweme_id] = {"status": resp.status_code, "body": resp.text[:300]}
        except Exception as e:
            results[aweme_id] = {"error": str(e)}
            print(f"      ERROR: {e}")
    return results


# ── Helpers ─────────────────────────────────────────────────────

def _extract_nested(d: Any, key: str) -> Any:
    if isinstance(d, dict):
        if key in d:
            return d[key]
        for v in d.values():
            r = _extract_nested(v, key)
            if r is not None:
                return r
    elif isinstance(d, list):
        for item in d:
            r = _extract_nested(item, key)
            if r is not None:
                return r
    return None


def _deep_find_key(d: Any, key: str) -> Any:
    """Like _extract_nested but returns the first non-None, non-zero match preferentially."""
    candidates = []

    def _search(obj):
        if isinstance(obj, dict):
            if key in obj:
                candidates.append(obj[key])
            for v in obj.values():
                _search(v)
        elif isinstance(obj, list):
            for item in obj:
                _search(item)

    _search(d)
    for c in candidates:
        if c and c != 0:
            return c
    return candidates[0] if candidates else None


async def get_test_aweme_ids(client: httpx.AsyncClient) -> Tuple[List[str], Optional[str]]:
    """Get test videos from Douyin recommend feed and return (aweme_ids, sec_uid)."""
    url = "https://www.douyin.com/aweme/v1/web/tab/feed/"
    params = {
        "device_platform": "webapp",
        "aid": "6383",
        "channel": "channel_pc_web",
        "count": "10",
        "version_code": "170400",
        "cookie_enabled": "true",
        "browser_language": "zh-CN",
        "browser_platform": "MacIntel",
    }
    signed = sign_url(url, params)
    h = headers_with_cookie({"Referer": "https://www.douyin.com/"})
    resp = await client.get(signed, headers=h)
    print(f"  Feed API HTTP {resp.status_code}")

    aweme_ids = []
    sec_uid = None
    if resp.status_code == 200:
        data = resp.json()
        aweme_list = data.get("aweme_list") or []
        for item in aweme_list:
            aid = item.get("aweme_id")
            if not aid:
                continue
            aweme_ids.append(aid)
            if not sec_uid:
                author = item.get("author") or {}
                sec_uid = author.get("sec_uid")
            desc = (item.get("desc", "") or "")[:40]
            stats = item.get("statistics") or {}
            pc = stats.get("play_count", "?")
            print(f"    Found: {aid} (feed play_count={pc}) — {desc}")
            if len(aweme_ids) >= 3:
                break

    return aweme_ids, sec_uid


# ── Main ────────────────────────────────────────────────────────

async def main():
    print("=" * 70)
    print("  Douyin Play Count Diagnostic Test")
    print("=" * 70)

    cookie = load_cookie()
    print(f"\nCookie: {'loaded' if cookie else 'MISSING'} ({len(cookie)} chars)")

    aweme_ids_arg = sys.argv[1:] if len(sys.argv) > 1 else []

    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
        if aweme_ids_arg:
            aweme_ids = aweme_ids_arg
            sec_uid = None
            print(f"\nUsing provided aweme_ids: {aweme_ids}")
        else:
            print("\n[Step 0] Searching for test videos...")
            aweme_ids, sec_uid = await get_test_aweme_ids(client)
            if not aweme_ids:
                print("FATAL: Cannot find any test videos via search API")
                return

        print(f"\nTest subjects: {aweme_ids}")
        print(f"Author sec_uid: {sec_uid or 'N/A'}")

        # ── Path A: v2/stats endpoint ──
        print("\n" + "─" * 70)
        print("[PATH A] POST /aweme/v2/web/aweme/stats/")
        print("─" * 70)
        result_a = await test_path_a(client, aweme_ids)

        await asyncio.sleep(1)

        # ── Path B: author post list ──
        if sec_uid:
            print("\n" + "─" * 70)
            print("[PATH B] GET /aweme/v1/web/aweme/post/ (author video list)")
            print("─" * 70)
            result_b = await test_path_b(client, sec_uid)
        else:
            print("\n[PATH B] SKIPPED — no sec_uid available")
            result_b = {"skipped": True}

        await asyncio.sleep(1)

        # ── Path C: SSR RENDER_DATA ──
        print("\n" + "─" * 70)
        print("[PATH C] SSR page RENDER_DATA parsing")
        print("─" * 70)
        result_c = await test_path_c(client, aweme_ids[:2])

        await asyncio.sleep(1)

        # ── Path D: v1/detail (current system approach) ──
        print("\n" + "─" * 70)
        print("[PATH D] GET /aweme/v1/web/aweme/detail/ (current system)")
        print("─" * 70)
        result_d = await test_path_d(client, aweme_ids)

    # ── Summary ──
    print("\n" + "=" * 70)
    print("  DIAGNOSTIC SUMMARY")
    print("=" * 70)

    def _verdict(results, path_name):
        if isinstance(results, dict) and results.get("skipped"):
            return "SKIPPED"
        found_any = False
        for aid, info in results.items():
            if isinstance(info, dict):
                pc = info.get("play_count")
                if pc and pc != "N/A" and pc != 0:
                    found_any = True
                    break
                videos = info.get("videos", [])
                for v in videos:
                    if v.get("play_count") and v["play_count"] != "N/A" and v["play_count"] != 0:
                        found_any = True
                        break
        return "PASS (play_count obtained)" if found_any else "FAIL (play_count=0 or N/A)"

    print(f"\n  Path A (v2/stats POST):     {_verdict(result_a, 'A')}")
    print(f"  Path B (author post list):  {_verdict(result_b, 'B')}")
    print(f"  Path C (SSR RENDER_DATA):   {_verdict(result_c, 'C')}")
    print(f"  Path D (v1/detail GET):     {_verdict(result_d, 'D')}")

    report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "aweme_ids": aweme_ids,
        "sec_uid": sec_uid,
        "path_a_v2_stats": result_a,
        "path_b_author_post": result_b,
        "path_c_ssr_render": result_c,
        "path_d_v1_detail": result_d,
    }
    report_path = os.path.join(PROJECT_ROOT, "scripts", "play_count_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)
    print(f"\n  Full report saved to: {report_path}")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
