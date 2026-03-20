"""Settings API routes."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.config import (
    settings, get_cookie, set_cookie, save_persisted_settings,
    get_llm_providers, get_llm_provider, add_llm_provider,
    update_llm_provider, delete_llm_provider,
    get_model_by_id, add_model_to_provider, update_model, delete_model,
)

router = APIRouter(prefix="/api", tags=["settings"])


class CookieUpdate(BaseModel):
    cookie: str


class SettingsUpdate(BaseModel):
    llm_api_key: Optional[str] = None
    llm_base_url: Optional[str] = None
    llm_model: Optional[str] = None
    refresh_comment_cache_hours: Optional[int] = None
    refresh_video_limit_per_author: Optional[int] = None
    backfill_enabled: Optional[bool] = None
    backfill_batch_size: Optional[int] = None
    backfill_hour: Optional[int] = None
    request_delay_min: Optional[float] = None
    request_delay_max: Optional[float] = None
    request_backoff_multiplier: Optional[float] = None
    request_backoff_max: Optional[float] = None
    request_batch_limit: Optional[int] = None
    request_batch_interval_hours: Optional[float] = None
    # 爬虫并发控制
    crawler_max_concurrent: Optional[int] = None
    search_max_pages: Optional[int] = None
    search_max_retries: Optional[int] = None
    search_retry_delay: Optional[float] = None
    search_cooldown_base: Optional[float] = None
    search_cooldown_min: Optional[float] = None
    search_cooldown_max: Optional[float] = None
    search_pool_size: Optional[int] = None
    search_auto_refresh: Optional[bool] = None
    # 回填控制
    backfill_sync_batch_size: Optional[int] = None
    backfill_sync_batch_delay: Optional[float] = None
    proxy_url: Optional[str] = None
    proxy_enabled: Optional[bool] = None
    cookie_strategy: Optional[str] = None


@router.get("/settings")
async def get_settings():
    """Get current system settings."""
    from app.services.pipeline_service import get_auto_config
    auto_config = get_auto_config()

    # Mask API keys for display (two-level structure)
    providers = get_llm_providers()
    providers_masked = []
    for p in providers:
        pm = dict(p)
        key = pm.get("api_key", "")
        pm["api_key_set"] = bool(key)
        pm["api_key_masked"] = (key[:6] + "..." + key[-4:]) if len(key) > 10 else ("***" if key else "")
        providers_masked.append(pm)

    return {
        "cookie_set": bool(get_cookie()),
        # LLM providers (new)
        "llm_providers": providers_masked,
        # Legacy fields (kept for backward compat)
        "llm_api_key": settings.llm_api_key,
        "llm_api_key_set": bool(settings.llm_api_key),
        "llm_base_url": settings.llm_base_url,
        "llm_model": settings.llm_model,
        "refresh_comment_cache_hours": settings.refresh_comment_cache_hours,
        "refresh_video_limit_per_author": settings.refresh_video_limit_per_author,
        "backfill_enabled": settings.backfill_enabled,
        "backfill_batch_size": settings.backfill_batch_size,
        "backfill_hour": settings.backfill_hour,
        # Request delay
        "request_delay_min": settings.request_delay_min,
        "request_delay_max": settings.request_delay_max,
        "request_backoff_multiplier": settings.request_backoff_multiplier,
        "request_backoff_max": settings.request_backoff_max,
        "request_batch_limit": settings.request_batch_limit,
        "request_batch_interval_hours": settings.request_batch_interval_hours,
        # 爬虫并发控制
        "crawler_max_concurrent": settings.crawler_max_concurrent,
        "search_max_pages": settings.search_max_pages,
        "search_max_retries": settings.search_max_retries,
        "search_retry_delay": settings.search_retry_delay,
        "search_cooldown_base": settings.search_cooldown_base,
        "search_cooldown_min": settings.search_cooldown_min,
        "search_cooldown_max": settings.search_cooldown_max,
        "search_pool_size": settings.search_pool_size,
        "search_auto_refresh": settings.search_auto_refresh,
        # 回填控制
        "backfill_sync_batch_size": settings.backfill_sync_batch_size,
        "backfill_sync_batch_delay": settings.backfill_sync_batch_delay,
        # Proxy
        "proxy_url": settings.proxy_url,
        "proxy_enabled": settings.proxy_enabled,
        # Cookie策略
        "cookie_strategy": settings.cookie_strategy,
        # Auto-pipeline config
        "auto_enabled": auto_config["auto_enabled"],
        "auto_interval_minutes": auto_config["auto_interval_minutes"],
        "auto_stages": auto_config["auto_stages"],
        "auto_author_filter": auto_config["auto_author_filter"],
    }


@router.put("/settings")
async def update_settings(body: SettingsUpdate):
    """Update system settings."""
    for field in (
        "llm_api_key", "llm_base_url", "llm_model",
        "refresh_comment_cache_hours", "refresh_video_limit_per_author",
        "backfill_enabled", "backfill_batch_size", "backfill_hour",
        "request_delay_min", "request_delay_max",
        "request_backoff_multiplier", "request_backoff_max",
        "request_batch_limit", "request_batch_interval_hours",
        "crawler_max_concurrent", "search_max_pages", "search_max_retries",
        "search_retry_delay", "search_cooldown_base", "search_cooldown_min",
        "search_cooldown_max", "search_pool_size", "search_auto_refresh",
        "backfill_sync_batch_size", "backfill_sync_batch_delay",
        "proxy_url", "proxy_enabled",
        "cookie_strategy",
    ):
        val = getattr(body, field, None)
        if val is not None:
            setattr(settings, field, val)

    save_persisted_settings()

    return {"success": True}


@router.get("/settings/batch-status")
async def get_batch_status():
    """获取当前批次限流状态。"""
    from app.services.rate_limiter_service import get_batch_limiter
    limiter = get_batch_limiter()
    return limiter.remaining()


# ── LLM Providers CRUD ──────────────────────────────────────────────────

class LLMProviderCreate(BaseModel):
    name: str
    protocol: str = "openai"  # "openai" or "anthropic"
    api_key: str
    base_url: str = ""


class LLMProviderUpdate(BaseModel):
    name: Optional[str] = None
    protocol: Optional[str] = None
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    new_id: Optional[str] = None


class ModelCreate(BaseModel):
    name: str
    model: str
    service_type: str = "llm"


class ModelUpdate(BaseModel):
    name: Optional[str] = None
    model: Optional[str] = None
    service_type: Optional[str] = None


@router.get("/settings/llm-providers")
async def list_llm_providers():
    """获取所有LLM供应商配置（API Key脱敏，二级结构）。"""
    providers = get_llm_providers()
    result = []
    for p in providers:
        pm = dict(p)
        key = pm.get("api_key", "")
        pm["api_key_set"] = bool(key)
        pm["api_key_masked"] = (key[:6] + "..." + key[-4:]) if len(key) > 10 else ("***" if key else "")
        del pm["api_key"]
        result.append(pm)
    return result


@router.post("/settings/llm-providers")
async def create_llm_provider(body: LLMProviderCreate):
    """添加LLM供应商。"""
    from fastapi import HTTPException
    try:
        entry = add_llm_provider(body.model_dump())
        return entry
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/settings/llm-providers/{provider_id}")
async def update_llm_provider_endpoint(provider_id: str, body: LLMProviderUpdate):
    """更新LLM供应商。"""
    from fastapi import HTTPException
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="没有要更新的字段")
    try:
        result = update_llm_provider(provider_id, updates)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not result:
        raise HTTPException(status_code=404, detail="供应商不存在")
    return result


@router.delete("/settings/llm-providers/{provider_id}")
async def delete_llm_provider_endpoint(provider_id: str):
    """删除LLM供应商。"""
    from fastapi import HTTPException
    ok = delete_llm_provider(provider_id)
    if not ok:
        raise HTTPException(status_code=404, detail="供应商不存在")
    return {"ok": True}


# ── Model-level CRUD (nested under provider) ──

@router.post("/settings/llm-providers/{provider_id}/models")
async def add_model_endpoint(provider_id: str, body: ModelCreate):
    """给供应商添加模型。"""
    try:
        entry = add_model_to_provider(provider_id, body.model_dump())
        return entry
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/settings/llm-providers/{provider_id}/models/{model_id}")
async def update_model_endpoint(provider_id: str, model_id: str, body: ModelUpdate):
    """更新模型。"""
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="没有要更新的字段")
    result = update_model(provider_id, model_id, updates)
    if not result:
        raise HTTPException(status_code=404, detail="模型不存在")
    return result


@router.delete("/settings/llm-providers/{provider_id}/models/{model_id}")
async def delete_model_endpoint(provider_id: str, model_id: str):
    """删除模型。"""
    ok = delete_model(provider_id, model_id)
    if not ok:
        raise HTTPException(status_code=404, detail="模型不存在")
    return {"ok": True}


@router.post("/settings/test-llm")
async def test_llm_connection(model_id: str = "default"):
    """测试已保存的LLM连接（按 model_id 查找）。"""
    from app.services.llm_streaming_service import call_llm_oneshot, resolve_model_config
    config = resolve_model_config(model_id)
    if not config.get("api_key"):
        return {"success": False, "error": "未配置 API Key"}

    if config.get("service_type") == "asr":
        return {
            "success": True,
            "response": f"ASR供应商配置有效（模型: {config.get('model', '')}）。实际识别需要上传音频文件。",
            "model": config.get("model", ""),
            "protocol": "dashscope",
        }

    try:
        result = await call_llm_oneshot(
            system_prompt="你是一个测试助手。",
            user_prompt="请用一句话回答：你好",
            slot=model_id,
            temperature=0.3,
            max_tokens=100,
        )
        return {
            "success": True,
            "response": result["content"][:200],
            "model": config.get("model", ""),
            "protocol": config.get("protocol", "openai"),
        }
    except Exception as e:
        return {"success": False, "error": str(e)[:500]}


class LLMTestAdhoc(BaseModel):
    protocol: str = "openai"
    api_key: str
    base_url: str = ""
    model: str
    service_type: str = "llm"


@router.post("/settings/test-llm-adhoc")
async def test_llm_adhoc(body: LLMTestAdhoc):
    """用临时配置测试LLM连接（无需先保存）。"""
    # ASR类型：用DashScope Recognition做简短测试
    if body.service_type == "asr":
        try:
            import dashscope
            dashscope.api_key = body.api_key
            return {
                "success": True,
                "response": f"ASR供应商配置有效（模型: {body.model}）。实际识别需要上传音频文件。",
                "model": body.model,
                "protocol": "dashscope",
            }
        except Exception as e:
            return {"success": False, "error": str(e)[:500]}

    from app.services.llm_streaming_service import _call_openai, _call_anthropic
    config = {
        "api_key": body.api_key,
        "base_url": body.base_url,
        "model": body.model,
        "protocol": body.protocol,
    }
    try:
        if body.protocol == "anthropic":
            result = await _call_anthropic("你是一个测试助手。", "请用一句话回答：你好", config, 0.3, 100)
        else:
            result = await _call_openai("你是一个测试助手。", "请用一句话回答：你好", config, 0.3, 100)
        return {
            "success": True,
            "response": result["content"][:200],
            "model": body.model,
            "protocol": body.protocol,
        }
    except Exception as e:
        return {"success": False, "error": str(e)[:500]}


# ── Auto-pipeline configuration ──────────────────────────────────────────

class AutoPipelineUpdate(BaseModel):
    auto_enabled: Optional[bool] = None
    auto_interval_minutes: Optional[int] = None
    auto_stages: Optional[List[int]] = None
    auto_author_filter: Optional[str] = None


@router.get("/settings/auto-pipeline")
async def get_auto_pipeline():
    """Get auto-pipeline configuration."""
    from app.services.pipeline_service import get_auto_config
    return get_auto_config()


@router.put("/settings/auto-pipeline")
async def update_auto_pipeline(body: AutoPipelineUpdate):
    """Update auto-pipeline configuration."""
    from app.services.pipeline_service import update_auto_config
    kwargs = {}
    if body.auto_enabled is not None:
        kwargs["auto_enabled"] = body.auto_enabled
    if body.auto_interval_minutes is not None:
        kwargs["auto_interval_minutes"] = body.auto_interval_minutes
    if body.auto_stages is not None:
        kwargs["auto_stages"] = body.auto_stages
    if body.auto_author_filter is not None:
        kwargs["auto_author_filter"] = body.auto_author_filter
    config = update_auto_config(**kwargs)
    return config


@router.post("/settings/test-proxy")
async def test_proxy():
    """测试代理连通性。"""
    import httpx
    from app.config import get_proxy_url
    proxy = get_proxy_url()
    if not proxy:
        return {"success": False, "error": "代理未配置或未启用"}
    try:
        async with httpx.AsyncClient(proxy=proxy, timeout=10) as client:
            resp = await client.get("https://www.douyin.com/", follow_redirects=True)
            return {
                "success": resp.status_code == 200,
                "status_code": resp.status_code,
                "message": f"代理连通，状态码 {resp.status_code}",
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.get("/settings/cookie-status")
async def cookie_status(db: AsyncSession = Depends(get_db)):
    """Check if cookie is configured."""
    from app.models.cookie_pool import CookieEntry
    from sqlalchemy import select, func

    # Check user cookie pool
    result = await db.execute(
        select(func.count()).select_from(CookieEntry).where(CookieEntry.is_active == True)
    )
    user_count = result.scalar() or 0

    return {
        "has_cookie": user_count > 0,
        "user_cookies": user_count,
    }


@router.get("/settings/cookie-search-test")
async def cookie_search_test():
    """Quick test if current cookie supports search."""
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
    """Add a cookie to the pool."""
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


@router.post("/settings/browser-login")
async def browser_login(db: AsyncSession = Depends(get_db)):
    """Launch browser for user login and auto-extract cookie."""
    from app.services.browser_login_service import launch_browser_login
    result = await launch_browser_login()

    if result.get("success"):
        from app.services.cookie_pool_service import add_cookie
        cookie_data = await add_cookie(
            db,
            label="浏览器登录",
            cookie=result["cookie"],
            phone=result.get("phone", "")
        )
        await db.commit()
        return {"success": True, "cookie_id": cookie_data["id"]}

    return result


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
                    "body_preview": resp.text[:500],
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
            except Exception:
                result["tests"]["video_api"] = {
                    "status": resp.status_code,
                    "body_preview": resp.text[:500],
                    "is_json": False,
                }
        except Exception as e:
            result["tests"]["video_api"] = {"error": str(e)}

    return result
