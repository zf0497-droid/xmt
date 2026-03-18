"""DashScope Fun-ASR cloud-based speech recognition.

Uses Alibaba's DashScope Fun-ASR API for high-quality speech-to-text.
Replaces the local faster-whisper implementation for better accuracy,
proper punctuation, and simplified Chinese output.
"""

import os
import tempfile
import logging
import subprocess
import asyncio
from typing import Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


async def transcribe_from_url(video_url: str) -> Optional[str]:
    """Download video and transcribe audio using DashScope Fun-ASR API.

    Steps:
      1. Validate API key is configured
      2. Download the video to a temp file
      3. Extract audio using ffmpeg (16kHz mono WAV)
      4. Call DashScope Fun-ASR non-streaming API
      5. Collect all recognized sentences
      6. Clean up temp files

    Returns the full transcription text, or None on failure.
    """
    if not video_url:
        return None

    # Check API key
    api_key = settings.asr_api_key
    if not api_key:
        logger.error("DashScope API key not configured. Please set it in Settings.")
        return None

    tmp_video = None
    tmp_audio = None

    try:
        # Step 1: Download video
        logger.info(f"Downloading video for ASR transcription: {video_url[:80]}...")
        from app.config import get_cookie

        # 根据URL判断平台，设置正确的Referer和Cookie
        url_lower = video_url.lower()
        if "xiaohongshu" in url_lower or "xhscdn" in url_lower or "xhs" in url_lower:
            referer = "https://www.xiaohongshu.com/"
            cookie_str = ""  # 小红书CDN不需要Cookie
        elif "toutiao" in url_lower or "snssdk" in url_lower or "ixigua" in url_lower:
            referer = "https://m.toutiao.com/"
            cookie_str = ""
        else:
            referer = "https://www.douyin.com/"
            # 优先用真实Cookie下载（抖音无水印URL通常需要真实Cookie）
            cookie_str = get_cookie() or get_cookie()

        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/131.0.0.0 Safari/537.36",
            "Referer": referer,
        }
        if cookie_str:
            headers["Cookie"] = cookie_str

        async with httpx.AsyncClient(timeout=120, follow_redirects=True, verify=False) as client:
            resp = await client.get(video_url, headers=headers)
            if resp.status_code != 200:
                logger.error(f"Video download failed: status {resp.status_code}, url={video_url[:100]}")
                return None

            tmp_video = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
            tmp_video.write(resp.content)
            tmp_video.close()
            logger.info(f"Video downloaded: {os.path.getsize(tmp_video.name)} bytes")

        # Step 2: Extract audio (16kHz mono WAV — required by Fun-ASR)
        tmp_audio_path = tmp_video.name.replace(".mp4", ".wav")
        result = subprocess.run(
            [
                "ffmpeg", "-i", tmp_video.name,
                "-vn", "-acodec", "pcm_s16le",
                "-ar", "16000", "-ac", "1",
                "-y", tmp_audio_path,
            ],
            capture_output=True,
            timeout=120,
        )
        if result.returncode != 0:
            logger.error(f"ffmpeg audio extraction failed: {result.stderr.decode()[:500]}")
            return None
        tmp_audio = tmp_audio_path
        logger.info(f"Audio extracted: {os.path.getsize(tmp_audio)} bytes")

        # Step 3: Call DashScope Fun-ASR (synchronous SDK, run in thread)
        model_name = settings.asr_model or "fun-asr-realtime"
        logger.info(f"Calling DashScope Fun-ASR (model={model_name})...")

        full_text = await asyncio.to_thread(
            _call_dashscope_asr, api_key, model_name, tmp_audio
        )

        if full_text:
            logger.info(f"DashScope transcription complete: {len(full_text)} chars")
        else:
            logger.warning("DashScope returned empty transcription")

        return full_text if full_text else None

    except subprocess.TimeoutExpired:
        logger.error("ffmpeg timed out during audio extraction")
        return None
    except Exception as e:
        logger.error(f"ASR transcription failed: {e}")
        return None
    finally:
        if tmp_video and os.path.exists(tmp_video.name):
            try:
                os.unlink(tmp_video.name)
            except Exception:
                pass
        if tmp_audio and os.path.exists(tmp_audio):
            try:
                os.unlink(tmp_audio)
            except Exception:
                pass


def _call_dashscope_asr(api_key: str, model_name: str, audio_path: str) -> Optional[str]:
    """Synchronous call to DashScope Fun-ASR API.

    This runs in a thread via asyncio.to_thread to avoid blocking the event loop.
    Uses non-streaming call() with a collector callback to gather all sentences.
    """
    try:
        import dashscope
        from dashscope.audio.asr import Recognition, RecognitionCallback, RecognitionResult
    except ImportError:
        logger.error(
            "dashscope SDK not installed. Install with: pip install dashscope"
        )
        return None

    # Set API key
    dashscope.api_key = api_key

    class _Collector(RecognitionCallback):
        """Collects sentence-end events from the ASR stream."""

        def __init__(self):
            self.sentences: list = []
            self.error_msg: Optional[str] = None

        def on_open(self) -> None:
            pass

        def on_event(self, result: RecognitionResult) -> None:
            sentence = result.get_sentence()
            if sentence and RecognitionResult.is_sentence_end(sentence):
                text = sentence.get("text", "").strip()
                if text:
                    self.sentences.append(text)

        def on_complete(self) -> None:
            pass

        def on_error(self, result: RecognitionResult) -> None:
            self.error_msg = str(result)

        def on_close(self) -> None:
            pass

    collector = _Collector()

    try:
        recognition = Recognition(
            model=model_name,
            callback=collector,
            format="wav",
            sample_rate=16000,
            language_hints=["zh", "en"],
        )

        # Non-streaming call — blocks until complete
        result = recognition.call(file=audio_path)

        if collector.error_msg:
            logger.error(f"DashScope ASR error in callback: {collector.error_msg}")

        # Prefer callback-collected sentences
        if collector.sentences:
            return "".join(collector.sentences)

        # Fallback: try to get from result directly
        if result is not None:
            sentences = result.get_sentence()
            if sentences:
                if isinstance(sentences, dict):
                    return sentences.get("text", "")
                texts = []
                for sentence in sentences:
                    text = sentence.get("text", "").strip()
                    if text:
                        texts.append(text)
                if texts:
                    return "".join(texts)

        logger.warning("DashScope returned no sentences")
        return None

    except Exception as e:
        logger.error(f"DashScope ASR call failed: {e}")
        try:
            resp = recognition.get_response()
            if resp:
                logger.error(f"DashScope error response: {resp}")
        except Exception:
            pass
        return None
