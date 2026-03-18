"""视频文案提取服务 — URL识别、音频提取、ASR转写。

支持两种模式：
1. 在线识别：粘贴视频URL → yt-dlp下载 → fun-asr-realtime流式转写
2. 本地文件：上传音视频文件 → ffmpeg提取音频 → fun-asr-realtime转写
"""

import asyncio
import json
import logging
import os
import re
import subprocess
import tempfile
from typing import AsyncGenerator

from app.config import settings

logger = logging.getLogger(__name__)


def _extract_url(text: str) -> str:
    """从分享文本中提取URL。支持抖音、小红书等平台的分享格式。"""
    match = re.search(r'https?://[^\s<>"\']+', text)
    return match.group(0).rstrip(",.;:!?，。；：！？") if match else text.strip()


def detect_platform(url: str) -> str:
    """根据URL识别平台。"""
    url_lower = url.lower()
    if any(k in url_lower for k in ("douyin.com", "iesdouyin.com", "v.douyin")):
        return "douyin"
    if any(k in url_lower for k in ("xiaohongshu.com", "xhslink.com", "xhs.cn")):
        return "xiaohongshu"
    if any(k in url_lower for k in ("toutiao.com", "snssdk.com", "ixigua.com", "365yg.com")):
        return "toutiao"
    if "bilibili.com" in url_lower or "b23.tv" in url_lower:
        return "bilibili"
    if "kuaishou.com" in url_lower:
        return "kuaishou"
    return "unknown"


def _sse_event(event: str, data: dict) -> str:
    """格式化SSE事件。"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _download_audio(url: str, output_path: str) -> str:
    """用yt-dlp下载视频音频。返回实际输出文件路径。"""
    cmd = [
        "yt-dlp",
        "--extract-audio",
        "--audio-format", "wav",
        "--audio-quality", "0",
        "--no-playlist",
        "--output", output_path,
        url,
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()

    if proc.returncode != 0:
        error_msg = stderr.decode()[:500] if stderr else "未知错误"
        raise RuntimeError(f"yt-dlp下载失败: {error_msg}")

    # yt-dlp可能修改扩展名，查找实际文件
    base = os.path.splitext(output_path)[0]
    for ext in (".wav", ".m4a", ".mp3", ".opus", ".webm"):
        candidate = base + ext
        if os.path.exists(candidate):
            return candidate

    if os.path.exists(output_path):
        return output_path

    raise RuntimeError("yt-dlp下载完成但找不到输出文件")


async def _transcribe_dashscope(audio_path: str) -> str:
    """调用DashScope Fun-ASR进行语音转写。"""
    try:
        import dashscope
        from dashscope.audio.asr import Transcription
    except ImportError:
        raise RuntimeError("dashscope库未安装，请运行: pip install dashscope")

    if not settings.asr_api_key:
        raise ValueError("ASR API Key未配置，请在设置页面配置")

    dashscope.api_key = settings.asr_api_key

    # 使用文件转写API
    # 先上传文件获取URL，或直接使用本地文件
    result = await asyncio.to_thread(
        Transcription.call,
        model=settings.asr_model,
        file_urls=[f"file://{os.path.abspath(audio_path)}"],
    )

    if result.status_code != 200:
        raise RuntimeError(f"ASR转写失败: {result.message}")

    # 提取转写文本
    text_parts = []
    if hasattr(result, 'output') and result.output:
        results = result.output.get("results", [])
        for r in results:
            transcription = r.get("transcription_url", "")
            if transcription:
                text_parts.append(transcription)
            # 直接文本结果
            text = r.get("text", "")
            if text:
                text_parts.append(text)

    if not text_parts:
        # 备用：尝试从sentence_list提取
        try:
            sentences = result.output.get("sentence_list", [])
            text_parts = [s.get("text", "") for s in sentences if s.get("text")]
        except (AttributeError, TypeError):
            pass

    return "\n".join(text_parts) if text_parts else ""


async def extract_text_stream(url: str) -> AsyncGenerator[str, None]:
    """从视频URL提取文案，SSE流式输出。

    流程：提取URL → 检测平台 → 下载音频 → ASR转写 → 返回文本
    """
    # 从分享文本中提取真实URL
    url = _extract_url(url)
    platform = detect_platform(url)

    yield _sse_event("extract_progress", {
        "step": "detecting",
        "progress": 10,
        "platform": platform,
    })

    # 创建临时目录
    with tempfile.TemporaryDirectory() as tmpdir:
        audio_path = os.path.join(tmpdir, "audio.wav")

        # 下载音频
        yield _sse_event("extract_progress", {
            "step": "downloading",
            "progress": 20,
        })

        try:
            actual_path = await _download_audio(url, audio_path)
        except Exception as e:
            yield _sse_event("error", {"message": f"下载失败: {str(e)[:300]}"})
            return

        yield _sse_event("extract_progress", {
            "step": "transcribing",
            "progress": 50,
        })

        # ASR转写
        try:
            text = await _transcribe_dashscope(actual_path)
        except Exception as e:
            yield _sse_event("error", {"message": f"转写失败: {str(e)[:300]}"})
            return

        if not text:
            yield _sse_event("error", {"message": "转写结果为空，视频可能没有语音内容"})
            return

        yield _sse_event("extract_progress", {
            "step": "completed",
            "progress": 100,
        })

        yield _sse_event("extracted", {
            "text": text,
            "metadata": {
                "platform": platform,
                "url": url,
                "char_count": len(text),
            },
        })


async def _extract_audio_from_file(input_path: str, output_wav: str) -> str:
    """用ffmpeg从音视频文件提取16kHz单声道WAV。"""
    cmd = [
        "ffmpeg", "-i", input_path,
        "-vn", "-acodec", "pcm_s16le",
        "-ar", "16000", "-ac", "1",
        "-y", output_wav,
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()

    if proc.returncode != 0:
        error_msg = stderr.decode()[:500] if stderr else "未知错误"
        raise RuntimeError(f"ffmpeg音频提取失败: {error_msg}")

    if not os.path.exists(output_wav):
        raise RuntimeError("ffmpeg完成但未找到输出文件")
    return output_wav


async def _transcribe_local_file(audio_path: str) -> str:
    """用DashScope Recognition（fun-asr-realtime）转写本地音频文件。

    复用dashscope_asr.py中的Recognition回调方式，支持本地wav文件。
    """
    try:
        from app.core.dashscope_asr import _call_dashscope_asr
    except ImportError:
        raise RuntimeError("dashscope_asr模块不可用")

    api_key = settings.asr_api_key
    if not api_key:
        raise ValueError("ASR API Key未配置，请在设置页面添加语音识别供应商")

    model_name = settings.asr_model or "fun-asr-realtime"

    text = await asyncio.to_thread(
        _call_dashscope_asr, api_key, model_name, audio_path
    )
    return text or ""


async def extract_file_stream(file_path: str, filename: str = "") -> AsyncGenerator[str, None]:
    """从本地音视频文件提取文案，SSE流式输出。

    流程：检测格式 → ffmpeg提取音频 → ASR转写 → 返回文本
    """
    ext = os.path.splitext(filename or file_path)[1].lower()
    is_audio = ext in (".wav", ".mp3", ".m4a", ".flac", ".ogg", ".opus", ".aac", ".wma")
    is_video = ext in (".mp4", ".mkv", ".avi", ".mov", ".flv", ".webm", ".ts", ".wmv")

    if not is_audio and not is_video:
        yield _sse_event("error", {"message": f"不支持的文件格式: {ext}，请上传音频或视频文件"})
        return

    file_size = os.path.getsize(file_path)
    file_mb = round(file_size / 1024 / 1024, 1)

    yield _sse_event("extract_progress", {
        "step": "preparing",
        "progress": 10,
        "filename": filename,
        "file_size_mb": file_mb,
    })

    with tempfile.TemporaryDirectory() as tmpdir:
        wav_path = os.path.join(tmpdir, "audio.wav")

        # 音频文件直接转换格式，视频文件提取音轨
        yield _sse_event("extract_progress", {
            "step": "extracting_audio",
            "progress": 30,
        })

        try:
            await _extract_audio_from_file(file_path, wav_path)
        except Exception as e:
            yield _sse_event("error", {"message": f"音频提取失败: {str(e)[:300]}"})
            return

        yield _sse_event("extract_progress", {
            "step": "transcribing",
            "progress": 50,
        })

        try:
            text = await _transcribe_local_file(wav_path)
        except Exception as e:
            yield _sse_event("error", {"message": f"语音识别失败: {str(e)[:300]}"})
            return

        if not text:
            yield _sse_event("error", {"message": "识别结果为空，文件可能没有语音内容"})
            return

        yield _sse_event("extract_progress", {
            "step": "completed",
            "progress": 100,
        })

        yield _sse_event("extracted", {
            "text": text,
            "metadata": {
                "source": "file_upload",
                "filename": filename,
                "file_size_mb": file_mb,
                "char_count": len(text),
            },
        })
