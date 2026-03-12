"""Settings API routes."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.config import settings, get_cookie, set_cookie, save_persisted_settings
from app.services.scheduler_service import start_scheduler, stop_scheduler, get_scheduler_status

router = APIRouter(prefix="/api", tags=["settings"])


class CookieUpdate(BaseModel):
    cookie: str


class SettingsUpdate(BaseModel):
    monitor_new_video_hours: Optional[int] = None
    monitor_growth_hours: Optional[int] = None
    monitor_new_interval_minutes: Optional[int] = None
    monitor_growth_interval_minutes: Optional[int] = None
    monitor_stable_interval_minutes: Optional[int] = None
    monitor_sniff_interval_minutes: Optional[int] = None
    llm_api_key: Optional[str] = None
    llm_base_url: Optional[str] = None
    llm_model: Optional[str] = None


@router.get("/settings")
async def get_settings():
    """Get current system settings."""
    return {
        "cookie_set": bool(get_cookie()),
        "monitor_new_video_hours": settings.monitor_new_video_hours,
        "monitor_growth_hours": settings.monitor_growth_hours,
        "monitor_new_interval_minutes": settings.monitor_new_interval_minutes,
        "monitor_growth_interval_minutes": settings.monitor_growth_interval_minutes,
        "monitor_stable_interval_minutes": settings.monitor_stable_interval_minutes,
        "monitor_sniff_interval_minutes": settings.monitor_sniff_interval_minutes,
        "llm_api_key": settings.llm_api_key,
        "llm_api_key_set": bool(settings.llm_api_key),
        "llm_base_url": settings.llm_base_url,
        "llm_model": settings.llm_model,
    }


@router.put("/settings")
async def update_settings(body: SettingsUpdate):
    """Update system settings."""
    for field in (
        "monitor_new_video_hours", "monitor_growth_hours",
        "monitor_new_interval_minutes", "monitor_growth_interval_minutes",
        "monitor_stable_interval_minutes", "monitor_sniff_interval_minutes",
        "llm_api_key", "llm_base_url", "llm_model",
    ):
        val = getattr(body, field, None)
        if val is not None:
            setattr(settings, field, val)

    save_persisted_settings()
    return {"success": True}


@router.get("/settings/cookie-status")
async def cookie_status():
    """Check if cookie is configured."""
    cookie = get_cookie()
    result = {
        "has_cookie": bool(cookie),
        "cookie_length": len(cookie) if cookie else 0,
    }

    # Check key tokens
    if cookie:
        result["has_msToken"] = "msToken=" in cookie
        result["has_ttwid"] = "ttwid=" in cookie
        result["has_sessionid"] = "sessionid=" in cookie

    return result


@router.get("/settings/cookie-search-test")
async def cookie_search_test():
    """Quick test if current cookie supports search (non-blocking, fast).

    Makes a minimal search request and checks if Douyin returns real results
    or an anti-bot empty response.
    """
    import httpx

    cookie = get_cookie()
    if not cookie:
        return {"ok": False, "reason": "未配置 Cookie"}

    try:
        from app.core.crawler import (
            _build_search_headers, _build_search_params,
            _sign_search_url, SEARCH_VIDEO_API, _COMMENT_UA,
        )

        headers = _build_search_headers()
        params = _build_search_params("测试", count=1)
        params["offset"] = "0"
        signed_url = _sign_search_url(SEARCH_VIDEO_API, params)

        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            resp = await client.get(signed_url, headers=headers)
            if resp.status_code != 200:
                return {"ok": False, "reason": f"HTTP {resp.status_code}"}

            data = resp.json()
            status_code = data.get("status_code", -1)
            if status_code != 0:
                return {"ok": False, "reason": f"API 返回 status_code={status_code}"}

            # Check if we got actual results or anti-bot empty response
            aweme_list = data.get("data", []) or data.get("aweme_list", [])
            has_more = data.get("has_more", 0)
            has_doodle = data.get("global_doodle_config") is not None

            if isinstance(aweme_list, list) and len(aweme_list) > 0:
                return {"ok": True, "reason": "搜索功能正常"}
            elif has_doodle and not has_more:
                return {
                    "ok": False,
                    "reason": "Cookie 已被抖音标记（反爬限制），搜索返回空结果。请在浏览器中重新登录抖音并更新 Cookie",
                }
            else:
                return {"ok": False, "reason": "搜索返回空结果，可能是临时限制"}

    except Exception as e:
        return {"ok": False, "reason": f"测试失败: {str(e)}"}


@router.post("/settings/cookie")
async def update_cookie(body: CookieUpdate):
    """Update the Douyin cookie."""
    set_cookie(body.cookie)
    return {"success": True, "cookie_length": len(body.cookie)}


# ── Cookie Pool ──────────────────────────────────────────────────────────

@router.get("/settings/cookie-pool")
async def list_cookie_pool(db: AsyncSession = Depends(get_db)):
    """List all cookies in the pool with health info."""
    from app.services.cookie_pool_service import list_cookies, get_pool_stats
    cookies = await list_cookies(db)
    stats = await get_pool_stats(db)
    return {"cookies": cookies, "stats": stats}


class CookiePoolAdd(BaseModel):
    label: str = ""
    cookie: str = ""
    phone: str = ""
    priority: int = 0


@router.post("/settings/cookie-pool")
async def add_to_cookie_pool(body: CookiePoolAdd, db: AsyncSession = Depends(get_db)):
    """Add a cookie to the pool.

    If cookie is empty but phone is provided, a placeholder entry is created
    (to be populated later via browser-login verification).
    """
    if not body.cookie and not body.phone:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="Cookie 或手机号至少提供一项")
    from app.services.cookie_pool_service import add_cookie
    result = await add_cookie(
        db, body.label or "新 Cookie", body.cookie,
        body.priority, phone=body.phone,
    )
    await db.commit()
    return result


class CookiePoolUpdate(BaseModel):
    label: Optional[str] = None
    cookie: Optional[str] = None
    phone: Optional[str] = None
    is_active: Optional[bool] = None
    priority: Optional[int] = None


@router.put("/settings/cookie-pool/{cookie_id}")
async def update_pool_cookie(
    cookie_id: int,
    body: CookiePoolUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update a cookie in the pool."""
    from app.services.cookie_pool_service import update_cookie_entry
    kwargs = {}
    if body.label is not None: kwargs["label"] = body.label
    if body.cookie is not None: kwargs["cookie"] = body.cookie
    if body.phone is not None: kwargs["phone"] = body.phone
    if body.is_active is not None: kwargs["is_active"] = body.is_active
    if body.priority is not None: kwargs["priority"] = body.priority
    result = await update_cookie_entry(db, cookie_id, **kwargs)
    await db.commit()
    return result or {"error": "Not found"}


@router.delete("/settings/cookie-pool/{cookie_id}")
async def delete_pool_cookie(cookie_id: int, db: AsyncSession = Depends(get_db)):
    """Remove a cookie from the pool."""
    from app.services.cookie_pool_service import delete_cookie_entry
    ok = await delete_cookie_entry(db, cookie_id)
    await db.commit()
    return {"deleted": ok}


@router.post("/settings/cookie-pool/reset")
async def reset_pool_search_status(db: AsyncSession = Depends(get_db)):
    """Reset all cookies' search_ok status to True."""
    from app.services.cookie_pool_service import reset_all_search_status
    await reset_all_search_status(db)
    await db.commit()
    return {"success": True}


@router.get("/monitor/status")
async def monitor_status():
    """Get monitoring scheduler status."""
    return get_scheduler_status()


@router.post("/monitor/start")
async def start_monitor():
    """Start the monitoring scheduler."""
    await start_scheduler()
    return {"success": True, "status": get_scheduler_status()}


@router.post("/monitor/stop")
async def stop_monitor():
    """Stop the monitoring scheduler."""
    await stop_scheduler()
    return {"success": True, "status": get_scheduler_status()}


@router.post("/settings/test-llm")
async def test_llm_connection(slot: Optional[str] = None):
    """Test the LLM API connection.

    Args:
        slot: Optional slot name (fast/standard/advanced). Tests default if not specified.
    """
    from app.services.llm_service import test_connection, ModelSlot
    target_slot = None
    if slot:
        try:
            target_slot = ModelSlot(slot)
        except ValueError:
            pass
    return await test_connection(slot=target_slot)


@router.get("/debug/test-api")
async def debug_test_api():
    """Debug: test Douyin API connectivity with current cookie."""
    import httpx
    cookie = get_cookie()
    result = {
        "cookie_length": len(cookie),
        "cookie_preview": cookie[:50] + "..." if len(cookie) > 50 else cookie,
        "tests": {}
    }

    # Get first author
    from app.database import AsyncSessionLocal
    from app.models.author import Author
    from sqlalchemy import select

    async with AsyncSessionLocal() as session:
        stmt = select(Author).limit(1)
        row = await session.execute(stmt)
        author = row.scalar_one_or_none()

    if not author:
        result["tests"]["error"] = "No authors in database"
        return result

    sec_uid = author.sec_uid
    result["sec_uid"] = sec_uid

    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Referer": "https://www.douyin.com/",
        "Accept": "application/json, text/plain, */*",
        "Cookie": cookie,
    }

    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
        # Test 1: User profile API
        try:
            resp = await client.get(
                "https://www.douyin.com/aweme/v1/web/user/profile/other/",
                params={"sec_user_id": sec_uid, "device_platform": "webapp", "aid": "6383"},
                headers=headers,
            )
            body = resp.text[:2000]
            try:
                jdata = resp.json()
                result["tests"]["profile_api"] = {
                    "status": resp.status_code,
                    "keys": list(jdata.keys()),
                    "has_user": "user" in jdata and bool(jdata.get("user")),
                    "status_code_field": jdata.get("status_code"),
                }
            except Exception:
                result["tests"]["profile_api"] = {
                    "status": resp.status_code,
                    "body_preview": body[:500],
                    "is_json": False,
                }
        except Exception as e:
            result["tests"]["profile_api"] = {"error": str(e)}

        # Test 2: Video list API
        try:
            resp = await client.get(
                "https://www.douyin.com/aweme/v1/web/aweme/post/",
                params={
                    "sec_user_id": sec_uid,
                    "max_cursor": "0",
                    "count": "5",
                    "device_platform": "webapp",
                    "aid": "6383",
                },
                headers=headers,
            )
            body = resp.text[:2000]
            try:
                jdata = resp.json()
                aweme_list = jdata.get("aweme_list")
                result["tests"]["video_api"] = {
                    "status": resp.status_code,
                    "keys": list(jdata.keys()),
                    "aweme_list_type": type(aweme_list).__name__ if aweme_list is not None else "None",
                    "aweme_count": len(aweme_list) if isinstance(aweme_list, list) else 0,
                    "has_more": jdata.get("has_more"),
                    "status_code_field": jdata.get("status_code"),
                }
                if isinstance(aweme_list, list) and aweme_list:
                    first = aweme_list[0]
                    result["tests"]["video_api"]["first_video"] = {
                        "aweme_id": first.get("aweme_id"),
                        "desc": (first.get("desc", ""))[:80],
                    }
            except Exception:
                result["tests"]["video_api"] = {
                    "status": resp.status_code,
                    "body_preview": body[:500],
                    "is_json": False,
                }
        except Exception as e:
            result["tests"]["video_api"] = {"error": str(e)}

        # Test 3: SSR page
        try:
            page_headers = dict(headers)
            page_headers["Accept"] = "text/html,application/xhtml+xml"
            resp = await client.get(
                f"https://www.douyin.com/user/{sec_uid}",
                headers=page_headers,
            )
            html = resp.text
            import re
            result["tests"]["ssr_page"] = {
                "status": resp.status_code,
                "html_length": len(html),
                "has_render_data": bool(re.search(r'RENDER_DATA', html)),
                "has_pace_f": bool(re.search(r'__pace_f', html)),
                "has_aweme": "aweme" in html.lower(),
                "script_count": len(re.findall(r'<script', html)),
                "title": (re.search(r'<title>(.*?)</title>', html).group(1) if re.search(r'<title>(.*?)</title>', html) else "none"),
            }
        except Exception as e:
            result["tests"]["ssr_page"] = {"error": str(e)}

    return result
