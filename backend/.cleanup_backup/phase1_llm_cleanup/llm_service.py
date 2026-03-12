"""Multi-model LLM service.

Provides a unified interface to call LLM APIs via OpenAI-compatible endpoints.
Supports three model slots (FAST / STANDARD / ADVANCED) with automatic fallback
to the default model when a slot is not configured.

Slot routing:
  - FAST: batch scoring, classification, comment intent analysis
  - STANDARD: deep analysis, content evaluation, viral pattern analysis
  - ADVANCED: strategy analysis, creation, keyword generation
"""

import logging
from enum import Enum
from typing import Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════
# Model slot definitions
# ═══════════════════════════════════════════════════════════════════════════

class ModelSlot(str, Enum):
    """LLM model slot for task-based routing."""
    FAST = "fast"           # Cheap, high-throughput (Gemini Flash, DeepSeek, etc.)
    STANDARD = "standard"   # Balanced (Claude Sonnet, GPT-4o-mini, etc.)
    ADVANCED = "advanced"   # High-quality (GPT-4o, Claude Sonnet/Opus, etc.)


# Default task-to-slot routing
TASK_SLOT_MAP: dict[str, ModelSlot] = {
    # Fast slot tasks
    "content_classify": ModelSlot.FAST,
    "author_filter_eval": ModelSlot.FAST,
    "content_quick_eval": ModelSlot.FAST,
    "comment_intent_classify": ModelSlot.FAST,
    "batch_score": ModelSlot.FAST,
    # Standard slot tasks
    "video_analysis": ModelSlot.STANDARD,
    "author_deep_eval": ModelSlot.STANDARD,
    "content_quality_eval": ModelSlot.STANDARD,
    "viral_pattern": ModelSlot.STANDARD,
    "framework_analysis": ModelSlot.STANDARD,
    # Advanced slot tasks
    "author_strategy": ModelSlot.ADVANCED,
    "creation_rewrite": ModelSlot.ADVANCED,
    "creation_generate": ModelSlot.ADVANCED,
    "keyword_generate": ModelSlot.ADVANCED,
}


def get_slot_for_task(task_type: str) -> ModelSlot:
    """Resolve the model slot for a given task type."""
    return TASK_SLOT_MAP.get(task_type, ModelSlot.STANDARD)


def _resolve_slot_config(slot: ModelSlot) -> tuple[str, str, str]:
    """Resolve API key, base URL, and model for a given slot.

    Falls back to the default (legacy) config when slot-specific config is empty.

    Returns:
        (api_key, base_url, model)
    """
    if slot == ModelSlot.FAST:
        api_key = settings.llm_fast_api_key or settings.llm_api_key
        base_url = settings.llm_fast_base_url or settings.llm_base_url or "https://openrouter.ai/api/v1"
        model = settings.llm_fast_model or settings.llm_model or "anthropic/claude-sonnet-4"
    elif slot == ModelSlot.ADVANCED:
        api_key = settings.llm_advanced_api_key or settings.llm_api_key
        base_url = settings.llm_advanced_base_url or settings.llm_base_url or "https://openrouter.ai/api/v1"
        model = settings.llm_advanced_model or settings.llm_model or "anthropic/claude-sonnet-4"
    else:  # STANDARD (default)
        api_key = settings.llm_standard_api_key or settings.llm_api_key
        base_url = settings.llm_standard_base_url or settings.llm_base_url or "https://openrouter.ai/api/v1"
        model = settings.llm_standard_model or settings.llm_model or "anthropic/claude-sonnet-4"

    return api_key, base_url, model


# ═══════════════════════════════════════════════════════════════════════════
# Core API call
# ═══════════════════════════════════════════════════════════════════════════

async def chat_completion(
    messages: list[dict],
    model: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: int = 4096,
    slot: ModelSlot = ModelSlot.STANDARD,
    task_type: Optional[str] = None,
) -> str:
    """Call LLM chat completion API with multi-model slot routing.

    Args:
        messages: List of message dicts with 'role' and 'content'.
        model: Explicit model override. If provided, bypasses slot routing.
        temperature: Sampling temperature (0-2). Default 0.7.
        max_tokens: Maximum tokens in response. Default 4096.
        slot: Model slot to use. Default STANDARD. Ignored if task_type is provided.
        task_type: Task type string (e.g. 'content_classify'). Auto-resolves to slot.

    Returns:
        The assistant's response text.

    Raises:
        ValueError: If API key is not configured.
        RuntimeError: If the API call fails.
    """
    # Resolve slot from task_type if provided
    if task_type:
        slot = get_slot_for_task(task_type)

    # Resolve config for the slot
    api_key, base_url, slot_model = _resolve_slot_config(slot)

    # Explicit model override takes precedence
    effective_model = model or slot_model

    if not api_key:
        raise ValueError(
            f"LLM API Key 未配置（模型槽位: {slot.value}）。"
            "请在系统设置中配置对应的 API Key"
        )

    logger.info(
        f"LLM call: slot={slot.value}, model={effective_model}, "
        f"messages={len(messages)}, temp={temperature}, max_tokens={max_tokens}"
    )

    try:
        async with httpx.AsyncClient(timeout=90) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "HTTP-Referer": "https://douyin-monitor.local",
                    "X-Title": "Douyin Monitor",
                    "Content-Type": "application/json",
                },
                json={
                    "model": effective_model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
            )

            if resp.status_code != 200:
                error_text = resp.text[:500]
                logger.error(f"LLM API error {resp.status_code}: {error_text}")
                raise RuntimeError(
                    f"LLM API 调用失败 (HTTP {resp.status_code}, "
                    f"slot={slot.value}, model={effective_model}): {error_text}"
                )

            data = resp.json()

            # Check for API-level errors
            if "error" in data:
                error_msg = data["error"].get("message", str(data["error"]))
                logger.error(f"LLM API returned error: {error_msg}")
                raise RuntimeError(f"LLM API 错误: {error_msg}")

            choices = data.get("choices", [])
            if not choices:
                raise RuntimeError("LLM API 返回空结果")

            content = choices[0].get("message", {}).get("content", "")
            if not content:
                raise RuntimeError("LLM API 返回空内容")

            # Log usage info
            usage = data.get("usage", {})
            if usage:
                logger.info(
                    f"LLM usage: slot={slot.value}, model={data.get('model', effective_model)}, "
                    f"prompt={usage.get('prompt_tokens', '?')}, "
                    f"completion={usage.get('completion_tokens', '?')}"
                )

            return content

    except httpx.TimeoutException:
        logger.error(f"LLM API call timed out (90s), slot={slot.value}")
        raise RuntimeError("LLM API 调用超时，请稍后重试")
    except httpx.ConnectError as e:
        logger.error(f"LLM API connection error: {e}")
        raise RuntimeError("无法连接 LLM API，请检查网络和 Base URL 配置")


# ═══════════════════════════════════════════════════════════════════════════
# Connection test
# ═══════════════════════════════════════════════════════════════════════════

async def test_connection(slot: Optional[ModelSlot] = None) -> dict:
    """Test the LLM API connection with a minimal request.

    Args:
        slot: Specific slot to test. If None, tests the default (legacy) config.

    Returns:
        dict with 'success', 'model', 'slot', 'message' fields.
    """
    effective_slot = slot or ModelSlot.STANDARD
    _, _, model = _resolve_slot_config(effective_slot)

    try:
        result = await chat_completion(
            messages=[{"role": "user", "content": "回复OK"}],
            max_tokens=10,
            temperature=0,
            slot=effective_slot,
        )
        return {
            "success": True,
            "slot": effective_slot.value,
            "model": model,
            "message": f"连接成功: {result.strip()[:50]}",
        }
    except Exception as e:
        return {
            "success": False,
            "slot": effective_slot.value,
            "model": model,
            "message": str(e),
        }
