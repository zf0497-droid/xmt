"""Application configuration with persistent cookie storage."""

import os
import json
import logging
import uuid
from typing import Optional
from pydantic_settings import BaseSettings

logger = logging.getLogger(__name__)

SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "db", "settings.json")


class Settings(BaseSettings):
    # App
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    debug: bool = False

    # Database (PostgreSQL)
    database_url: str = "postgresql+asyncpg://monitor:monitor123@localhost:5432/douyin_monitor"

    # Legacy monitoring fields (kept for settings.json backward compat, not actively used)
    default_check_interval: int = 60

    # Refresh settings (new)
    refresh_comment_cache_hours: int = 24     # comment cache duration
    refresh_video_limit_per_author: int = 10  # max videos to fetch per author

    # Backfill settings (new)
    backfill_enabled: bool = True             # enable intention data backfill
    backfill_batch_size: int = 100            # authors to process per batch
    backfill_hour: int = 2                    # hour to run backfill (0-23)

    # ASR (DashScope Fun-ASR) — legacy fields kept for backward compat
    asr_api_key: str = ""
    asr_model: str = "fun-asr-realtime"
    asr_base_url: str = ""  # 留空使用 DashScope 默认地址

    # Download
    download_dir: str = "./data/downloads"

    # LLM — Two-level providers structure (stored in settings.json as llm_providers)
    # Each provider: {id, name, protocol, api_key, base_url, models: [{id, name, model, service_type}]}
    # protocol: "openai" (OpenAI-compatible) or "anthropic" (native Anthropic HTTP)
    # model.service_type: "llm" / "asr" / "video" / "image" (default: "llm")
    # Backward compat: old llm_api_key/llm_base_url/llm_model kept for migration only
    llm_api_key: str = ""
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "anthropic/claude-sonnet-4"

    # Request delay (seconds) — 每次请求之间的随机延迟范围
    request_delay_min: float = 8.0   # 最小间隔（秒）
    request_delay_max: float = 10.0  # 最大间隔（秒）
    request_backoff_multiplier: float = 2.0  # 指数退避倍数
    request_backoff_max: float = 120.0       # 退避上限（秒）
    request_batch_limit: int = 100           # 单批次最大请求数
    request_batch_interval_hours: float = 12.0  # 批次间隔（小时）

    # 爬虫并发控制
    crawler_max_concurrent: int = 5          # 爬虫最大并发数
    search_max_pages: int = 15               # 搜索最大页数
    search_max_retries: int = 3              # 搜索最大重试次数
    search_retry_delay: float = 2.0          # 搜索重试延迟（秒）
    search_cooldown_base: float = 5.0        # 搜索冷却基准（秒）
    search_cooldown_min: float = 3.0         # 搜索冷却最小（秒）
    search_cooldown_max: float = 20.0        # 搜索冷却最大（秒）
    search_pool_size: int = 3                # 搜索并发池大小
    search_auto_refresh: bool = False        # 搜索后自动刷新博主数据（默认关闭）

    # 回填控制
    backfill_sync_batch_size: int = 20       # 回填每批任务数
    backfill_sync_batch_delay: float = 3.0   # 回填批次间延迟（秒）

    # Proxy
    proxy_url: str = ""  # 单个代理（向后兼容）
    proxy_list: list = []  # 代理列表（优先使用）
    proxy_enabled: bool = False

    # Cookie策略
    cookie_strategy: str = "user_only"  # 只使用用户Cookie池

    # Webhook
    webhook_url: str = ""
    webhook_type: str = "wechat"  # wechat / feishu / dingtalk

    # TTS (Phase 3)
    tts_engine: str = "indextts2-local"  # indextts2-local / qwen3-tts-local / cosyvoice
    tts_api_key: str = ""         # DashScope API Key (for CosyVoice API)
    tts_default_voice: str = "longxiaochun_v2"
    tts_cosyvoice_model: str = "cosyvoice-v2"
    tts_voice_clone_base_url: str = ""
    tts_local_primary_engine: str = "indextts2-local"
    tts_local_clone_engine: str = "qwen3-tts-local"
    # Deprecated local engine fields (kept for settings.json backward compat)
    tts_cosyvoice_local_url: str = "http://127.0.0.1:9880"
    tts_gptsovits_local_url: str = "http://127.0.0.1:9881"
    tts_gptsovits_prompt_text: str = ""
    tts_gptsovits_text_lang: str = "zh"
    tts_gptsovits_prompt_lang: str = "zh"
    tts_local_timeout_sec: int = 300
    tts_local_auto_manage: bool = True
    tts_local_autostart: bool = True
    tts_local_autofill: bool = True
    tts_local_auto_install: bool = True
    tts_local_auto_install_on_start: bool = True
    tts_local_install_root: str = ""
    tts_local_install_max_retries: int = 2
    tts_local_install_retry_base_sec: int = 20
    tts_cosyvoice_local_start_cmd: str = ""
    tts_gptsovits_local_start_cmd: str = ""
    tts_qwen3_local_url: str = "http://127.0.0.1:9882"
    tts_qwen3_model: str = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
    tts_qwen3_local_start_cmd: str = ""
    tts_indextts2_local_url: str = "http://127.0.0.1:9883"
    tts_indextts2_model: str = "IndexTeam/IndexTTS2"
    tts_indextts2_local_start_cmd: str = ""
    tts_cosyvoice_local_model: str = "iic/CosyVoice2-0.5B"
    tts_local_workdir: str = ""
    minimax_api_key: str = ""
    minimax_group_id: str = ""
    minimax_base_url: str = "https://api.minimaxi.com"
    tts_minimax_model: str = "speech-2.8-hd"

    # Digital Human (Phase 3)
    digital_human_engine: str = "latentsync"  # latentsync / silicon / omnihuman
    digital_human_api_key: str = ""
    digital_human_api_url: str = ""
    dh_latentsync_url: str = "http://127.0.0.1:9870"
    dh_default_inference_steps: int = 15
    dh_default_guidance_scale: float = 1.5
    dh_enable_face_enhance: bool = True
    dh_facefusion_model: str = "gfpgan_1.4"
    dh_facefusion_blend: int = 80
    dh_local_auto_manage: bool = True
    dh_local_autostart: bool = True
    dh_local_auto_install: bool = True
    dh_local_auto_install_on_start: bool = True
    dh_local_install_root: str = ""
    dh_local_install_max_retries: int = 2
    dh_local_install_retry_base_sec: int = 20
    dh_latentsync_start_cmd: str = ""
    dh_facefusion_dir: str = ""

    # Media output
    media_output_dir: str = "./data/media"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()


def get_cookie() -> str:
    """获取Cookie（已废弃，强制使用Cookie池）。

    ⚠️ 此函数已废弃！所有Cookie获取必须通过Cookie池。
    为了向后兼容保留此函数，但会从Cookie池获取并自动轮换。

    新代码请使用：
        from app.services.cookie_rotation_service import cookie_manager
        cookie = await cookie_manager.get_cookie()
    """
    import asyncio
    from app.services.cookie_rotation_service import cookie_manager

    # 同步包装异步调用
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # 如果在异步上下文中，创建新任务
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future = pool.submit(asyncio.run, cookie_manager.get_cookie())
                return future.result(timeout=5) or ""
        else:
            return asyncio.run(cookie_manager.get_cookie()) or ""
    except Exception as e:
        logger.warning(f"Cookie池获取失败: {e}，返回空Cookie")
        return ""


def set_cookie(cookie: str) -> None:
    """Update cookie (deprecated - use Cookie pool instead)."""
    logger.warning("set_cookie() is deprecated. Please add cookies via Cookie pool API.")



def get_proxy_url() -> Optional[str]:
    """获取代理地址（已改为使用代理池轮换）。

    新代码请使用：
        from app.services.proxy_rotation_service import proxy_manager
        proxy = proxy_manager.get_proxy()
    """
    from app.services.proxy_rotation_service import proxy_manager
    return proxy_manager.get_proxy()


# ── Persistent settings (JSON file, same pattern as cookie) ──

def load_persisted_settings() -> None:
    """Load persisted settings from file on startup."""
    global _llm_providers
    try:
        abs_path = os.path.abspath(SETTINGS_FILE)
        if os.path.exists(abs_path):
            with open(abs_path, "r") as f:
                data = json.load(f)
            if "asr_api_key" in data:
                settings.asr_api_key = data["asr_api_key"]
            if "asr_model" in data:
                settings.asr_model = data["asr_model"]
            if "asr_base_url" in data:
                settings.asr_base_url = data["asr_base_url"]
            # LLM providers (two-level: provider → models)
            if "llm_providers" in data and isinstance(data["llm_providers"], list):
                raw = data["llm_providers"]
                if raw and "models" in raw[0]:
                    # Already new two-level format
                    _llm_providers = raw
                else:
                    # Old flat format → migrate to two-level
                    # Ensure all have service_type
                    for p in raw:
                        if "service_type" not in p:
                            p["service_type"] = "llm"
                    # Migrate standalone ASR fields
                    has_asr = any(p.get("service_type") == "asr" for p in raw)
                    if not has_asr and data.get("asr_api_key") and data.get("asr_model"):
                        raw.append({
                            "id": "asr-default", "name": "语音识别", "protocol": "openai",
                            "api_key": data["asr_api_key"], "base_url": data.get("asr_base_url", ""),
                            "model": data["asr_model"], "service_type": "asr",
                        })
                    _llm_providers = _migrate_flat_to_nested(raw)
                    save_persisted_settings()
            else:
                # Migrate from legacy fixed slots → flat → nested
                flat = _migrate_legacy_llm_to_providers(data)
                _llm_providers = _migrate_flat_to_nested(flat)
                save_persisted_settings()
            # Keep legacy fields for backward compat
            if "llm_api_key" in data:
                settings.llm_api_key = data["llm_api_key"]
            if "llm_base_url" in data:
                settings.llm_base_url = data["llm_base_url"]
            if "llm_model" in data:
                settings.llm_model = data["llm_model"]
            # Request delay
            for _rdk in ("request_delay_min", "request_delay_max",
                         "request_backoff_multiplier", "request_backoff_max"):
                if _rdk in data:
                    setattr(settings, _rdk, float(data[_rdk]))
            if "request_batch_limit" in data:
                settings.request_batch_limit = int(data["request_batch_limit"])
            if "request_batch_interval_hours" in data:
                settings.request_batch_interval_hours = float(data["request_batch_interval_hours"])
            # 爬虫并发控制
            for _ck in ("crawler_max_concurrent", "search_max_pages", "search_max_retries",
                         "search_pool_size", "backfill_sync_batch_size"):
                if _ck in data:
                    setattr(settings, _ck, int(data[_ck]))
            for _ck in ("search_retry_delay", "search_cooldown_base", "search_cooldown_min",
                         "search_cooldown_max", "backfill_sync_batch_delay"):
                if _ck in data:
                    setattr(settings, _ck, float(data[_ck]))
            if "search_auto_refresh" in data:
                settings.search_auto_refresh = bool(data["search_auto_refresh"])
            # Proxy
            if "proxy_url" in data:
                settings.proxy_url = data["proxy_url"]
            if "proxy_enabled" in data:
                settings.proxy_enabled = bool(data["proxy_enabled"])
            if "webhook_url" in data:
                settings.webhook_url = data["webhook_url"]
            if "webhook_type" in data:
                settings.webhook_type = data["webhook_type"]
            # Media settings (Phase 3)
            if "tts_engine" in data:
                settings.tts_engine = data["tts_engine"]
            if "tts_api_key" in data:
                settings.tts_api_key = data["tts_api_key"]
            if "tts_default_voice" in data:
                settings.tts_default_voice = data["tts_default_voice"]
            if "tts_cosyvoice_model" in data:
                settings.tts_cosyvoice_model = data["tts_cosyvoice_model"]
            if "tts_voice_clone_base_url" in data:
                settings.tts_voice_clone_base_url = data["tts_voice_clone_base_url"]
            if "tts_local_primary_engine" in data:
                settings.tts_local_primary_engine = data["tts_local_primary_engine"]
            if "tts_local_clone_engine" in data:
                settings.tts_local_clone_engine = data["tts_local_clone_engine"]
            if "tts_cosyvoice_local_url" in data:
                settings.tts_cosyvoice_local_url = data["tts_cosyvoice_local_url"]
            if "tts_gptsovits_local_url" in data:
                settings.tts_gptsovits_local_url = data["tts_gptsovits_local_url"]
            if "tts_gptsovits_prompt_text" in data:
                settings.tts_gptsovits_prompt_text = data["tts_gptsovits_prompt_text"]
            if "tts_gptsovits_text_lang" in data:
                settings.tts_gptsovits_text_lang = data["tts_gptsovits_text_lang"]
            if "tts_gptsovits_prompt_lang" in data:
                settings.tts_gptsovits_prompt_lang = data["tts_gptsovits_prompt_lang"]
            if "tts_local_timeout_sec" in data:
                settings.tts_local_timeout_sec = int(data["tts_local_timeout_sec"])
            if "tts_local_auto_manage" in data:
                settings.tts_local_auto_manage = bool(data["tts_local_auto_manage"])
            if "tts_local_autostart" in data:
                settings.tts_local_autostart = bool(data["tts_local_autostart"])
            if "tts_local_autofill" in data:
                settings.tts_local_autofill = bool(data["tts_local_autofill"])
            if "tts_local_auto_install" in data:
                settings.tts_local_auto_install = bool(data["tts_local_auto_install"])
            if "tts_local_auto_install_on_start" in data:
                settings.tts_local_auto_install_on_start = bool(data["tts_local_auto_install_on_start"])
            if "tts_local_install_root" in data:
                settings.tts_local_install_root = data["tts_local_install_root"]
            if "tts_local_install_max_retries" in data:
                settings.tts_local_install_max_retries = int(data["tts_local_install_max_retries"])
            if "tts_local_install_retry_base_sec" in data:
                settings.tts_local_install_retry_base_sec = int(data["tts_local_install_retry_base_sec"])
            if "tts_cosyvoice_local_start_cmd" in data:
                settings.tts_cosyvoice_local_start_cmd = data["tts_cosyvoice_local_start_cmd"]
            if "tts_gptsovits_local_start_cmd" in data:
                settings.tts_gptsovits_local_start_cmd = data["tts_gptsovits_local_start_cmd"]
            if "tts_qwen3_local_url" in data:
                settings.tts_qwen3_local_url = data["tts_qwen3_local_url"]
            if "tts_qwen3_model" in data:
                settings.tts_qwen3_model = data["tts_qwen3_model"]
            if "tts_qwen3_local_start_cmd" in data:
                settings.tts_qwen3_local_start_cmd = data["tts_qwen3_local_start_cmd"]
            if "tts_indextts2_local_url" in data:
                settings.tts_indextts2_local_url = data["tts_indextts2_local_url"]
            if "tts_indextts2_model" in data:
                settings.tts_indextts2_model = data["tts_indextts2_model"]
            if "tts_indextts2_local_start_cmd" in data:
                settings.tts_indextts2_local_start_cmd = data["tts_indextts2_local_start_cmd"]
            if "tts_cosyvoice_local_model" in data:
                settings.tts_cosyvoice_local_model = data["tts_cosyvoice_local_model"]
            if "tts_local_workdir" in data:
                settings.tts_local_workdir = data["tts_local_workdir"]
            if "minimax_api_key" in data:
                settings.minimax_api_key = data["minimax_api_key"]
            if "minimax_group_id" in data:
                settings.minimax_group_id = data["minimax_group_id"]
            if "minimax_base_url" in data:
                settings.minimax_base_url = data["minimax_base_url"]
            if "tts_minimax_model" in data:
                settings.tts_minimax_model = data["tts_minimax_model"]
            if "digital_human_engine" in data:
                settings.digital_human_engine = data["digital_human_engine"]
            if "digital_human_api_key" in data:
                settings.digital_human_api_key = data["digital_human_api_key"]
            if "digital_human_api_url" in data:
                settings.digital_human_api_url = data["digital_human_api_url"]
            for _dhk in (
                "dh_default_inference_steps", "dh_default_guidance_scale", "dh_enable_face_enhance",
                "dh_latentsync_url", "dh_facefusion_model", "dh_facefusion_blend",
                "dh_local_auto_manage", "dh_local_autostart", "dh_local_auto_install",
                "dh_local_auto_install_on_start", "dh_local_install_root",
                "dh_local_install_max_retries", "dh_local_install_retry_base_sec",
                "dh_latentsync_start_cmd", "dh_facefusion_dir",
            ):
                if _dhk in data:
                    val = data[_dhk]
                    if isinstance(getattr(settings, _dhk, None), bool):
                        val = bool(val)
                    elif isinstance(getattr(settings, _dhk, None), int):
                        val = int(val)
                    setattr(settings, _dhk, val)
            # Sync ASR fields from providers for downstream compat
            _sync_asr_from_providers()
            logger.info("Persisted settings loaded from file")
    except Exception as e:
        logger.warning(f"Failed to load persisted settings: {e}")


def save_persisted_settings() -> None:
    """Save current runtime settings to file."""
    try:
        abs_path = os.path.abspath(SETTINGS_FILE)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        data = {
            # LLM providers (dynamic list, includes ASR/video/image types)
            "llm_providers": _llm_providers,
            # Legacy fields (kept for migration compat)
            "llm_api_key": settings.llm_api_key,
            "llm_base_url": settings.llm_base_url,
            "llm_model": settings.llm_model,
            "request_delay_min": settings.request_delay_min,
            "request_delay_max": settings.request_delay_max,
            "request_backoff_multiplier": settings.request_backoff_multiplier,
            "request_backoff_max": settings.request_backoff_max,
            "request_batch_limit": settings.request_batch_limit,
            "request_batch_interval_hours": settings.request_batch_interval_hours,
            "crawler_max_concurrent": settings.crawler_max_concurrent,
            "search_max_pages": settings.search_max_pages,
            "search_max_retries": settings.search_max_retries,
            "search_retry_delay": settings.search_retry_delay,
            "search_cooldown_base": settings.search_cooldown_base,
            "search_cooldown_min": settings.search_cooldown_min,
            "search_cooldown_max": settings.search_cooldown_max,
            "search_pool_size": settings.search_pool_size,
            "search_auto_refresh": settings.search_auto_refresh,
            "backfill_sync_batch_size": settings.backfill_sync_batch_size,
            "backfill_sync_batch_delay": settings.backfill_sync_batch_delay,
            "proxy_url": settings.proxy_url,
            "proxy_enabled": settings.proxy_enabled,
            "webhook_url": settings.webhook_url,
            "webhook_type": settings.webhook_type,
            "tts_engine": settings.tts_engine,
            "tts_api_key": settings.tts_api_key,
            "tts_default_voice": settings.tts_default_voice,
            "tts_cosyvoice_model": settings.tts_cosyvoice_model,
            "tts_voice_clone_base_url": settings.tts_voice_clone_base_url,
            "tts_local_primary_engine": settings.tts_local_primary_engine,
            "tts_local_clone_engine": settings.tts_local_clone_engine,
            "tts_cosyvoice_local_url": settings.tts_cosyvoice_local_url,
            "tts_gptsovits_local_url": settings.tts_gptsovits_local_url,
            "tts_gptsovits_prompt_text": settings.tts_gptsovits_prompt_text,
            "tts_gptsovits_text_lang": settings.tts_gptsovits_text_lang,
            "tts_gptsovits_prompt_lang": settings.tts_gptsovits_prompt_lang,
            "tts_local_timeout_sec": settings.tts_local_timeout_sec,
            "tts_local_auto_manage": settings.tts_local_auto_manage,
            "tts_local_autostart": settings.tts_local_autostart,
            "tts_local_autofill": settings.tts_local_autofill,
            "tts_local_auto_install": settings.tts_local_auto_install,
            "tts_local_auto_install_on_start": settings.tts_local_auto_install_on_start,
            "tts_local_install_root": settings.tts_local_install_root,
            "tts_local_install_max_retries": settings.tts_local_install_max_retries,
            "tts_local_install_retry_base_sec": settings.tts_local_install_retry_base_sec,
            "tts_cosyvoice_local_start_cmd": settings.tts_cosyvoice_local_start_cmd,
            "tts_gptsovits_local_start_cmd": settings.tts_gptsovits_local_start_cmd,
            "tts_qwen3_local_url": settings.tts_qwen3_local_url,
            "tts_qwen3_model": settings.tts_qwen3_model,
            "tts_qwen3_local_start_cmd": settings.tts_qwen3_local_start_cmd,
            "tts_indextts2_local_url": settings.tts_indextts2_local_url,
            "tts_indextts2_model": settings.tts_indextts2_model,
            "tts_indextts2_local_start_cmd": settings.tts_indextts2_local_start_cmd,
            "tts_cosyvoice_local_model": settings.tts_cosyvoice_local_model,
            "tts_local_workdir": settings.tts_local_workdir,
            "minimax_api_key": settings.minimax_api_key,
            "minimax_group_id": settings.minimax_group_id,
            "minimax_base_url": settings.minimax_base_url,
            "tts_minimax_model": settings.tts_minimax_model,
            "digital_human_engine": settings.digital_human_engine,
            "digital_human_api_key": settings.digital_human_api_key,
            "digital_human_api_url": settings.digital_human_api_url,
            "dh_latentsync_url": settings.dh_latentsync_url,
            "dh_default_inference_steps": settings.dh_default_inference_steps,
            "dh_default_guidance_scale": settings.dh_default_guidance_scale,
            "dh_enable_face_enhance": settings.dh_enable_face_enhance,
            "dh_facefusion_model": settings.dh_facefusion_model,
            "dh_facefusion_blend": settings.dh_facefusion_blend,
            "dh_local_auto_manage": settings.dh_local_auto_manage,
            "dh_local_autostart": settings.dh_local_autostart,
            "dh_local_auto_install": settings.dh_local_auto_install,
            "dh_local_auto_install_on_start": settings.dh_local_auto_install_on_start,
            "dh_local_install_root": settings.dh_local_install_root,
            "dh_local_install_max_retries": settings.dh_local_install_max_retries,
            "dh_local_install_retry_base_sec": settings.dh_local_install_retry_base_sec,
            "dh_latentsync_start_cmd": settings.dh_latentsync_start_cmd,
            "dh_facefusion_dir": settings.dh_facefusion_dir,
        }
        with open(abs_path, "w") as f:
            json.dump(data, f)
    except Exception as e:
        logger.warning(f"Failed to save persisted settings: {e}")


# ── LLM Providers (two-level: provider → models) ──

_llm_providers: list[dict] = []


def get_llm_providers() -> list[dict]:
    """获取所有供应商配置（含 models 子列表）。"""
    return list(_llm_providers)


def get_llm_provider(provider_id: str) -> Optional[dict]:
    """按供应商ID获取。"""
    for p in _llm_providers:
        if p["id"] == provider_id:
            return dict(p)
    return None


def add_llm_provider(provider: dict) -> dict:
    """添加供应商（不含 model），返回添加后的配置。"""
    required = {"name", "protocol", "api_key"}
    for k in required:
        if not provider.get(k):
            raise ValueError(f"缺少必填字段: {k}")
    if provider["protocol"] not in ("openai", "anthropic"):
        raise ValueError("protocol 必须是 openai 或 anthropic")
    provided_id = provider.get("id", "").strip()
    if not provided_id or any(p["id"] == provided_id for p in _llm_providers):
        provided_id = uuid.uuid4().hex[:8]
    entry = {
        "id": provided_id,
        "name": provider["name"],
        "protocol": provider["protocol"],
        "api_key": provider["api_key"],
        "base_url": provider.get("base_url", ""),
        "models": [],
    }
    _llm_providers.append(entry)
    save_persisted_settings()
    return entry


def update_llm_provider(provider_id: str, updates: dict) -> Optional[dict]:
    """更新供应商凭证信息。"""
    for p in _llm_providers:
        if p["id"] == provider_id:
            for k in ("name", "protocol", "api_key", "base_url"):
                if k in updates:
                    p[k] = updates[k]
            if "new_id" in updates and updates["new_id"] != provider_id:
                new_id = updates["new_id"]
                for other in _llm_providers:
                    if other["id"] == new_id and other is not p:
                        raise ValueError(f"ID '{new_id}' 已存在")
                p["id"] = new_id
            save_persisted_settings()
            return dict(p)
    return None


def delete_llm_provider(provider_id: str) -> bool:
    """删除供应商（含其下所有模型）。"""
    global _llm_providers
    before = len(_llm_providers)
    _llm_providers = [p for p in _llm_providers if p["id"] != provider_id]
    if len(_llm_providers) < before:
        _sync_asr_from_providers()
        save_persisted_settings()
        return True
    return False


def get_model_by_id(model_id: str) -> Optional[dict]:
    """遍历所有供应商找 model，返回合并后的 dict（给 resolve_model_config 用）。
    返回: {id, name, protocol, api_key, base_url, model, service_type}
    """
    for p in _llm_providers:
        for m in p.get("models", []):
            if m["id"] == model_id:
                return {
                    "id": m["id"],
                    "name": m.get("name", m["model"]),
                    "protocol": p["protocol"],
                    "api_key": p["api_key"],
                    "base_url": p.get("base_url", ""),
                    "model": m["model"],
                    "service_type": m.get("service_type", "llm"),
                }
    return None


def add_model_to_provider(provider_id: str, model: dict) -> dict:
    """给供应商添加模型，自动生成 model id。"""
    for p in _llm_providers:
        if p["id"] == provider_id:
            if not model.get("model"):
                raise ValueError("缺少必填字段: model")
            model_id = model.get("id", "").strip()
            if not model_id:
                model_id = uuid.uuid4().hex[:8]
            entry = {
                "id": model_id,
                "name": model.get("name", model["model"]),
                "model": model["model"],
                "service_type": model.get("service_type", "llm"),
            }
            if "models" not in p:
                p["models"] = []
            p["models"].append(entry)
            _sync_asr_from_providers()
            save_persisted_settings()
            return entry
    raise ValueError("供应商不存在")


def update_model(provider_id: str, model_id: str, updates: dict) -> Optional[dict]:
    """更新模型。"""
    for p in _llm_providers:
        if p["id"] == provider_id:
            for m in p.get("models", []):
                if m["id"] == model_id:
                    for k in ("name", "model", "service_type"):
                        if k in updates:
                            m[k] = updates[k]
                    _sync_asr_from_providers()
                    save_persisted_settings()
                    return dict(m)
    return None


def delete_model(provider_id: str, model_id: str) -> bool:
    """删除模型。"""
    for p in _llm_providers:
        if p["id"] == provider_id:
            before = len(p.get("models", []))
            p["models"] = [m for m in p.get("models", []) if m["id"] != model_id]
            if len(p["models"]) < before:
                _sync_asr_from_providers()
                save_persisted_settings()
                return True
    return False


def _sync_asr_from_providers() -> None:
    """将供应商列表中第一个 ASR 类型的配置同步到 settings.asr_* 字段，保持下游兼容。"""
    for p in _llm_providers:
        for m in p.get("models", []):
            if m.get("service_type") == "asr":
                settings.asr_api_key = p.get("api_key", "")
                settings.asr_model = m.get("model", "fun-asr-realtime")
                settings.asr_base_url = p.get("base_url", "")
                return
    settings.asr_api_key = ""
    settings.asr_model = "fun-asr-realtime"
    settings.asr_base_url = ""


def _migrate_flat_to_nested(flat_providers: list[dict]) -> list[dict]:
    """将旧的扁平 provider 列表按 api_key+base_url+protocol 分组为二级结构。"""
    groups: dict[str, dict] = {}
    for p in flat_providers:
        key = f"{p.get('api_key', '')}|{p.get('base_url', '')}|{p.get('protocol', 'openai')}"
        if key not in groups:
            groups[key] = {
                "id": uuid.uuid4().hex[:8],
                "name": p.get("name", "未命名"),
                "protocol": p.get("protocol", "openai"),
                "api_key": p.get("api_key", ""),
                "base_url": p.get("base_url", ""),
                "models": [],
            }
        groups[key]["models"].append({
            "id": p["id"],  # 保留原 id，历史数据兼容
            "name": p.get("name", p.get("model", "")),
            "model": p.get("model", ""),
            "service_type": p.get("service_type", "llm"),
        })
    return list(groups.values())


def _migrate_legacy_llm_to_providers(data: dict) -> list[dict]:
    """从旧的固定槽位格式迁移到扁平列表（再由 _migrate_flat_to_nested 转二级）。"""
    providers = []
    # default slot
    if data.get("llm_api_key") and data.get("llm_model"):
        providers.append({
            "id": "default",
            "name": "默认模型",
            "protocol": "openai",
            "api_key": data["llm_api_key"],
            "base_url": data.get("llm_base_url", "https://openrouter.ai/api/v1"),
            "model": data["llm_model"],
            "service_type": "llm",
        })
    # fast/standard/advanced slots
    slot_names = {"fast": "快速模型", "standard": "标准模型", "advanced": "高级模型"}
    for slot, label in slot_names.items():
        key = data.get(f"llm_{slot}_api_key", "")
        model = data.get(f"llm_{slot}_model", "")
        base = data.get(f"llm_{slot}_base_url", "")
        if key and model:
            providers.append({
                "id": slot,
                "name": label,
                "protocol": "openai",
                "api_key": key,
                "base_url": base or data.get("llm_base_url", ""),
                "model": model,
                "service_type": "llm",
            })
    # Migrate legacy ASR fields into providers list
    if data.get("asr_api_key") and data.get("asr_model"):
        providers.append({
            "id": "asr-default",
            "name": "语音识别",
            "protocol": "openai",
            "api_key": data["asr_api_key"],
            "base_url": data.get("asr_base_url", ""),
            "model": data["asr_model"],
            "service_type": "asr",
        })
    return providers


# Load on module import
load_persisted_settings()
