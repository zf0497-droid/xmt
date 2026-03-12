"""Application configuration with persistent cookie storage."""

import os
import json
import logging
from pydantic_settings import BaseSettings

logger = logging.getLogger(__name__)

COOKIE_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "db", "cookie.json")
SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "db", "settings.json")


class Settings(BaseSettings):
    # App
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    debug: bool = False

    # Database
    database_url: str = "sqlite+aiosqlite:///./data/db/monitor.db"

    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_URL: str = "redis://localhost:6379/0"

    # Douyin
    douyin_cookie: str = ""

    # Monitoring — adaptive frequency (lifecycle-based)
    default_check_interval: int = 60  # minutes (legacy fallback)
    monitor_new_video_hours: int = 72         # videos younger than this are "new"
    monitor_growth_hours: int = 168           # videos between new_video_hours and this are "growth"
    monitor_new_interval_minutes: int = 30    # check interval during new-video phase
    monitor_growth_interval_minutes: int = 240  # check interval during growth phase (4h)
    monitor_stable_interval_minutes: int = 1440  # check interval during stable phase (24h)
    monitor_sniff_interval_minutes: int = 30     # lightweight new-video sniff interval

    # ASR (DashScope Fun-ASR)
    asr_api_key: str = ""
    asr_model: str = "fun-asr-realtime"

    # Download
    download_dir: str = "./data/downloads"

    # LLM — Default (legacy single-model config, also serves as fallback)
    llm_api_key: str = ""
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "anthropic/claude-sonnet-4"

    # LLM — Fast slot (batch scoring, classification, comment intent analysis)
    llm_fast_api_key: str = ""
    llm_fast_base_url: str = ""
    llm_fast_model: str = ""

    # LLM — Standard slot (deep analysis, content evaluation)
    llm_standard_api_key: str = ""
    llm_standard_base_url: str = ""
    llm_standard_model: str = ""

    # LLM — Advanced slot (strategy analysis, creation, keyword generation)
    llm_advanced_api_key: str = ""
    llm_advanced_base_url: str = ""
    llm_advanced_model: str = ""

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

# On startup, load cookie from file if available
_runtime_cookie: str = ""


def _load_cookie_from_file() -> str:
    """Load cookie from persistent file storage."""
    try:
        abs_path = os.path.abspath(COOKIE_FILE)
        if os.path.exists(abs_path):
            with open(abs_path, "r") as f:
                data = json.load(f)
                return data.get("cookie", "")
    except Exception as e:
        logger.warning(f"Failed to load cookie from file: {e}")
    return ""


def _save_cookie_to_file(cookie: str) -> None:
    """Save cookie to persistent file storage."""
    try:
        abs_path = os.path.abspath(COOKIE_FILE)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, "w") as f:
            json.dump({"cookie": cookie}, f)
    except Exception as e:
        logger.warning(f"Failed to save cookie to file: {e}")


def get_cookie() -> str:
    """Get the current Douyin cookie.

    Priority: runtime > file > .env
    """
    global _runtime_cookie
    if _runtime_cookie:
        return _runtime_cookie
    file_cookie = _load_cookie_from_file()
    if file_cookie:
        _runtime_cookie = file_cookie
        return file_cookie
    return settings.douyin_cookie


def set_cookie(cookie: str) -> None:
    """Update the Douyin cookie (persisted to file)."""
    global _runtime_cookie
    _runtime_cookie = cookie
    _save_cookie_to_file(cookie)
    logger.info(f"Cookie updated and saved ({len(cookie)} chars)")


# ── Persistent settings (JSON file, same pattern as cookie) ──

def load_persisted_settings() -> None:
    """Load persisted settings from file on startup."""
    try:
        abs_path = os.path.abspath(SETTINGS_FILE)
        if os.path.exists(abs_path):
            with open(abs_path, "r") as f:
                data = json.load(f)
            if "default_check_interval" in data:
                settings.default_check_interval = data["default_check_interval"]
            for _mkey in (
                "monitor_new_video_hours", "monitor_growth_hours",
                "monitor_new_interval_minutes", "monitor_growth_interval_minutes",
                "monitor_stable_interval_minutes", "monitor_sniff_interval_minutes",
            ):
                if _mkey in data:
                    setattr(settings, _mkey, data[_mkey])
            if "asr_api_key" in data:
                settings.asr_api_key = data["asr_api_key"]
            if "asr_model" in data:
                settings.asr_model = data["asr_model"]
            # Legacy migration: ignore old whisper_model
            if "llm_api_key" in data:
                settings.llm_api_key = data["llm_api_key"]
            if "llm_base_url" in data:
                settings.llm_base_url = data["llm_base_url"]
            if "llm_model" in data:
                settings.llm_model = data["llm_model"]
            # Multi-model slots
            for slot in ("fast", "standard", "advanced"):
                for field in ("api_key", "base_url", "model"):
                    key = f"llm_{slot}_{field}"
                    if key in data:
                        setattr(settings, key, data[key])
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
            logger.info("Persisted settings loaded from file")
    except Exception as e:
        logger.warning(f"Failed to load persisted settings: {e}")


def save_persisted_settings() -> None:
    """Save current runtime settings to file."""
    try:
        abs_path = os.path.abspath(SETTINGS_FILE)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        data = {
            "default_check_interval": settings.default_check_interval,
            "monitor_new_video_hours": settings.monitor_new_video_hours,
            "monitor_growth_hours": settings.monitor_growth_hours,
            "monitor_new_interval_minutes": settings.monitor_new_interval_minutes,
            "monitor_growth_interval_minutes": settings.monitor_growth_interval_minutes,
            "monitor_stable_interval_minutes": settings.monitor_stable_interval_minutes,
            "monitor_sniff_interval_minutes": settings.monitor_sniff_interval_minutes,
            "asr_api_key": settings.asr_api_key,
            "asr_model": settings.asr_model,
            "llm_api_key": settings.llm_api_key,
            "llm_base_url": settings.llm_base_url,
            "llm_model": settings.llm_model,
            # Multi-model slots
            "llm_fast_api_key": settings.llm_fast_api_key,
            "llm_fast_base_url": settings.llm_fast_base_url,
            "llm_fast_model": settings.llm_fast_model,
            "llm_standard_api_key": settings.llm_standard_api_key,
            "llm_standard_base_url": settings.llm_standard_base_url,
            "llm_standard_model": settings.llm_standard_model,
            "llm_advanced_api_key": settings.llm_advanced_api_key,
            "llm_advanced_base_url": settings.llm_advanced_base_url,
            "llm_advanced_model": settings.llm_advanced_model,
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


# Load on module import
load_persisted_settings()
