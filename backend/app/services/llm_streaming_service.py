"""LLM流式调用服务 — 支持OpenAI兼容协议 + Anthropic原生协议。

从动态 llm_providers 列表读取配置，按 provider_id 查找。
"""

import json
import logging
from typing import AsyncGenerator

import httpx

from app.config import get_llm_providers, get_model_by_id

logger = logging.getLogger(__name__)


def resolve_model_config(slot: str = "default") -> dict:
    """按model ID查找LLM配置（二级结构）。

    查找顺序：精确匹配 model id → "default" → 第一个可用非ASR model → 空
    返回: {"id", "name", "protocol", "api_key", "base_url", "model", "service_type"}
    """
    # 精确匹配 model id
    config = get_model_by_id(slot)
    if config and config.get("api_key") and config.get("model"):
        return config

    # fallback: 查找 "default"
    if slot != "default":
        config = get_model_by_id("default")
        if config and config.get("api_key") and config.get("model"):
            return config

    # fallback: 第一个有效的非ASR model
    for p in get_llm_providers():
        if p.get("api_key"):
            for m in p.get("models", []):
                if m.get("model") and m.get("service_type") != "asr":
                    return {
                        "id": m["id"],
                        "name": m.get("name", m["model"]),
                        "protocol": p.get("protocol", "openai"),
                        "api_key": p["api_key"],
                        "base_url": p.get("base_url", ""),
                        "model": m["model"],
                        "service_type": m.get("service_type", "llm"),
                    }

    return {"id": "", "name": "", "protocol": "openai", "api_key": "", "base_url": "", "model": ""}


async def stream_chat_completion(
    system_prompt: str,
    user_prompt: str,
    slot: str = "default",
    temperature: float = 0.8,
    max_tokens: int = 4096,
) -> AsyncGenerator[str, None]:
    """流式调用LLM，逐token yield文本内容。自动根据 protocol 选择协议。"""
    config = resolve_model_config(slot)
    if not config["api_key"]:
        raise ValueError("LLM API Key未配置，请在设置页面配置")

    protocol = config.get("protocol", "openai")
    if protocol == "anthropic":
        async for chunk in _stream_anthropic(system_prompt, user_prompt, config, temperature, max_tokens):
            yield chunk
    else:
        async for chunk in _stream_openai(system_prompt, user_prompt, config, temperature, max_tokens):
            yield chunk


async def stream_chat_messages(
    messages: list[dict],
    slot: str = "default",
    temperature: float = 0.8,
    max_tokens: int = 4096,
) -> AsyncGenerator[str, None]:
    """流式调用LLM，支持多轮messages数组。

    messages格式: [{"role": "system"/"user"/"assistant", "content": "..."}]
    自动根据protocol选择协议。
    """
    config = resolve_model_config(slot)
    if not config["api_key"]:
        raise ValueError("LLM API Key未配置，请在设置页面配置")

    protocol = config.get("protocol", "openai")
    if protocol == "anthropic":
        async for chunk in _stream_anthropic_messages(messages, config, temperature, max_tokens):
            yield chunk
    else:
        async for chunk in _stream_openai_messages(messages, config, temperature, max_tokens):
            yield chunk


async def _stream_openai_messages(
    messages: list[dict], config: dict, temperature: float, max_tokens: int,
) -> AsyncGenerator[str, None]:
    """OpenAI兼容协议 — 多轮messages流式调用。"""
    url = f"{config['base_url'].rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config["model"],
        "messages": messages,
        "stream": True,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0)) as client:
        async with client.stream("POST", url, json=payload, headers=headers) as resp:
            if resp.status_code != 200:
                body = await resp.aread()
                raise ValueError(f"LLM API错误 {resp.status_code}: {body.decode()[:500]}")
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data_str = line[6:]
                if data_str.strip() == "[DONE]":
                    break
                try:
                    chunk = json.loads(data_str)
                    delta = chunk.get("choices", [{}])[0].get("delta", {})
                    content = delta.get("content", "")
                    if content:
                        yield content
                except (json.JSONDecodeError, IndexError, KeyError):
                    continue


def _convert_content_for_anthropic(content):
    """将OpenAI格式的content转换为Anthropic格式。

    - 字符串 → 直接返回
    - 数组 → 转换image_url块为Anthropic的image块
    """
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return content

    converted = []
    for block in content:
        if block.get("type") == "image_url":
            # OpenAI: {"type":"image_url","image_url":{"url":"data:image/png;base64,XXXX"}}
            # Anthropic: {"type":"image","source":{"type":"base64","media_type":"image/png","data":"XXXX"}}
            data_url = block.get("image_url", {}).get("url", "")
            if data_url.startswith("data:"):
                # 解析 data:image/png;base64,XXXX
                header, _, b64data = data_url.partition(",")
                media_type = header.split(";")[0].replace("data:", "")
                converted.append({
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": media_type,
                        "data": b64data,
                    },
                })
            else:
                converted.append(block)
        else:
            converted.append(block)
    return converted


async def _stream_anthropic_messages(
    messages: list[dict], config: dict, temperature: float, max_tokens: int,
) -> AsyncGenerator[str, None]:
    """Anthropic协议 — 多轮messages流式调用。"""
    base_url = (config.get("base_url") or "https://api.anthropic.com").rstrip("/")
    url = f"{base_url}/v1/messages"
    headers = {
        "x-api-key": config["api_key"],
        "anthropic-version": _ANTHROPIC_API_VERSION,
        "Content-Type": "application/json",
    }

    # Anthropic: system单独提取，其余为messages（content需要格式转换）
    system_text = ""
    chat_messages = []
    for m in messages:
        if m["role"] == "system":
            sys_content = m["content"]
            if isinstance(sys_content, str):
                system_text += sys_content + "\n\n"
            else:
                # system含多模态内容，提取文本部分
                for block in sys_content:
                    if block.get("type") == "text":
                        system_text += block.get("text", "") + "\n\n"
        else:
            chat_messages.append({
                "role": m["role"],
                "content": _convert_content_for_anthropic(m["content"]),
            })

    if not chat_messages:
        chat_messages = [{"role": "user", "content": "请开始。"}]

    payload = {
        "model": config["model"],
        "system": system_text.strip(),
        "messages": chat_messages,
        "stream": True,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0)) as client:
        async with client.stream("POST", url, json=payload, headers=headers) as resp:
            if resp.status_code != 200:
                body = await resp.aread()
                raise ValueError(f"Anthropic API错误 {resp.status_code}: {body.decode()[:500]}")
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data_str = line[6:]
                if data_str.strip() == "[DONE]":
                    break
                try:
                    event = json.loads(data_str)
                    event_type = event.get("type", "")
                    if event_type == "content_block_delta":
                        delta = event.get("delta", {})
                        if delta.get("type") == "text_delta":
                            text = delta.get("text", "")
                            if text:
                                yield text
                except (json.JSONDecodeError, KeyError):
                    continue


async def call_llm_oneshot(
    system_prompt: str,
    user_prompt: str,
    slot: str = "default",
    temperature: float = 0.7,
    max_tokens: int = 4096,
) -> dict:
    """非流式调用LLM，返回完整响应。

    返回: {"content": str, "usage": {...}}
    """
    config = resolve_model_config(slot)
    if not config["api_key"]:
        raise ValueError("LLM API Key未配置，请在设置页面配置")

    protocol = config.get("protocol", "openai")
    if protocol == "anthropic":
        return await _call_anthropic(system_prompt, user_prompt, config, temperature, max_tokens)
    else:
        return await _call_openai(system_prompt, user_prompt, config, temperature, max_tokens)


def get_available_model_slots() -> list[dict]:
    """返回分组结构的模型列表（给前端 ModelSlotSelector 用）。
    返回: [{provider_id, provider_name, models: [{slot, label, model, protocol}]}]
    """
    groups = []
    for p in get_llm_providers():
        if not p.get("api_key"):
            continue
        models = []
        for m in p.get("models", []):
            if m.get("model") and m.get("service_type") != "asr":
                models.append({
                    "slot": m["id"],
                    "label": m.get("name", m["model"]),
                    "model": m["model"],
                    "protocol": p.get("protocol", "openai"),
                })
        if models:
            groups.append({
                "provider_id": p["id"],
                "provider_name": p.get("name", ""),
                "models": models,
            })
    return groups


# ══════════════════════════════════════════════════════
# OpenAI 兼容协议
# ══════════════════════════════════════════════════════

async def _stream_openai(
    system_prompt: str, user_prompt: str,
    config: dict, temperature: float, max_tokens: int,
) -> AsyncGenerator[str, None]:
    url = f"{config['base_url'].rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config["model"],
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "stream": True,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0)) as client:
        async with client.stream("POST", url, json=payload, headers=headers) as resp:
            if resp.status_code != 200:
                body = await resp.aread()
                raise ValueError(f"LLM API错误 {resp.status_code}: {body.decode()[:500]}")
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data_str = line[6:]
                if data_str.strip() == "[DONE]":
                    break
                try:
                    chunk = json.loads(data_str)
                    delta = chunk.get("choices", [{}])[0].get("delta", {})
                    content = delta.get("content", "")
                    if content:
                        yield content
                except (json.JSONDecodeError, IndexError, KeyError):
                    continue


async def _call_openai(
    system_prompt: str, user_prompt: str,
    config: dict, temperature: float, max_tokens: int,
) -> dict:
    url = f"{config['base_url'].rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config["model"],
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0)) as client:
        resp = await client.post(url, json=payload, headers=headers)
        if resp.status_code != 200:
            raise ValueError(f"LLM API错误 {resp.status_code}: {resp.text[:500]}")
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return {"content": content, "usage": usage}


# ══════════════════════════════════════════════════════
# Anthropic 原生协议（自封装HTTP）
# ══════════════════════════════════════════════════════

_ANTHROPIC_API_VERSION = "2023-06-01"


async def _stream_anthropic(
    system_prompt: str, user_prompt: str,
    config: dict, temperature: float, max_tokens: int,
) -> AsyncGenerator[str, None]:
    """Anthropic Messages API 流式调用。

    参考: https://docs.anthropic.com/en/api/messages-streaming
    """
    base_url = (config.get("base_url") or "https://api.anthropic.com").rstrip("/")
    url = f"{base_url}/v1/messages"
    headers = {
        "x-api-key": config["api_key"],
        "anthropic-version": _ANTHROPIC_API_VERSION,
        "Content-Type": "application/json",
    }
    payload = {
        "model": config["model"],
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_prompt}],
        "stream": True,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0)) as client:
        async with client.stream("POST", url, json=payload, headers=headers) as resp:
            if resp.status_code != 200:
                body = await resp.aread()
                raise ValueError(f"Anthropic API错误 {resp.status_code}: {body.decode()[:500]}")
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data_str = line[6:]
                if data_str.strip() == "[DONE]":
                    break
                try:
                    event = json.loads(data_str)
                    event_type = event.get("type", "")
                    if event_type == "content_block_delta":
                        delta = event.get("delta", {})
                        if delta.get("type") == "text_delta":
                            text = delta.get("text", "")
                            if text:
                                yield text
                except (json.JSONDecodeError, KeyError):
                    continue


async def _call_anthropic(
    system_prompt: str, user_prompt: str,
    config: dict, temperature: float, max_tokens: int,
) -> dict:
    """Anthropic Messages API 非流式调用。"""
    base_url = (config.get("base_url") or "https://api.anthropic.com").rstrip("/")
    url = f"{base_url}/v1/messages"
    headers = {
        "x-api-key": config["api_key"],
        "anthropic-version": _ANTHROPIC_API_VERSION,
        "Content-Type": "application/json",
    }
    payload = {
        "model": config["model"],
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0)) as client:
        resp = await client.post(url, json=payload, headers=headers)
        if resp.status_code != 200:
            raise ValueError(f"Anthropic API错误 {resp.status_code}: {resp.text[:500]}")
        data = resp.json()
        # Anthropic response: {"content": [{"type": "text", "text": "..."}], "usage": {...}}
        content_blocks = data.get("content", [])
        text = "".join(b.get("text", "") for b in content_blocks if b.get("type") == "text")
        usage = data.get("usage", {})
        return {
            "content": text,
            "usage": {
                "prompt_tokens": usage.get("input_tokens", 0),
                "completion_tokens": usage.get("output_tokens", 0),
                "total_tokens": usage.get("input_tokens", 0) + usage.get("output_tokens", 0),
            },
        }
