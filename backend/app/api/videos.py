"""Video management API routes."""

import logging
import re
import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import httpx

from app.database import get_db
from app.models.video import Video
from app.models.author import Author
from app.services import video_service, subtitle_service, download_service
from app.services.video_service import ensure_fresh_video_url
from app.services.entity_ssot_service import upsert_author_ssot, upsert_video_ssot
from app.utils.helpers import calculate_pages

logger = logging.getLogger(__name__)
_STRONG_TRANSCRIPT_SOURCES = {"subtitle", "asr", "whisper"}
_TRANSCRIPT_TASKS: Dict[str, Dict[str, Any]] = {}
_TRANSCRIPT_VIDEO_TASK: Dict[int, str] = {}


class VideoMonitorUpdate(BaseModel):
    independent_monitor: Optional[bool] = None
    monitor_interval_minutes: Optional[int] = None


class ImportFromSearchRequest(BaseModel):
    """Import a search result into the video library for full detail viewing."""
    aweme_id: str
    desc: str = ""
    cover_url: str = ""
    video_url: str = ""
    duration: int = 0
    # Author
    author_sec_uid: str = ""
    author_nickname: str = ""
    author_avatar_url: str = ""
    author_follower_count: int = 0
    # Metrics
    digg_count: int = 0
    comment_count: int = 0
    share_count: int = 0
    collect_count: int = 0
    play_count: int = 0
    publish_time: int = 0


class ShareResolveRequest(BaseModel):
    text: str


def _extract_first_url(text: str) -> Optional[str]:
    match = re.search(r"(https?://[^\s]+)", text or "")
    if not match:
        return None
    return match.group(1).rstrip("，。；,.;）)")


def _extract_aweme_id(raw: str) -> Optional[str]:
    if not raw:
        return None
    patterns = [
        r"/video/(\d+)",
        r"modal_id=(\d+)",
        r"aweme_id=(\d+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, raw)
        if match:
            return match.group(1)
    # fallback: 15+ digits often means aweme id
    match = re.search(r"\b(\d{15,22})\b", raw)
    if match:
        return match.group(1)
    return None

router = APIRouter(prefix="/api/videos", tags=["videos"])


def _is_strong_transcript_payload(transcript: str, source: str) -> bool:
    return bool((transcript or "").strip()) and (source or "").strip().lower() in _STRONG_TRANSCRIPT_SOURCES


def _upsert_transcript_task(task_id: str, *, video_id: int, status: str, message: str = "", source: str = "") -> None:
    task = _TRANSCRIPT_TASKS.get(task_id, {})
    task.update({
        "task_id": task_id,
        "video_id": video_id,
        "status": status,
        "message": message,
        "source": source or task.get("source", ""),
        "updated_at": datetime.utcnow().isoformat(),
    })
    _TRANSCRIPT_TASKS[task_id] = task


def _ensure_transcript_task(video_id: int) -> str:
    existing = _TRANSCRIPT_VIDEO_TASK.get(video_id)
    if existing and _TRANSCRIPT_TASKS.get(existing, {}).get("status") == "processing":
        return existing
    task_id = uuid.uuid4().hex
    _TRANSCRIPT_VIDEO_TASK[video_id] = task_id
    _upsert_transcript_task(
        task_id,
        video_id=video_id,
        status="processing",
        message="正在提取文案...",
    )
    return task_id


@router.post("/resolve-share-link")
async def resolve_share_link(
    body: ShareResolveRequest,
    db: AsyncSession = Depends(get_db),
):
    """Resolve share text/link to video detail and transcript.

    支持抖音、小红书、今日头条三个平台。
    优先使用移动端分享页解析（不走API，反爬概率低）。
    """
    text = (body.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="text is required")

    from app.core.mobile_video_parser import (
        parse_share_url, detect_platform as detect_plat, extract_url_from_text,
    )

    detected_url = _extract_first_url(text) or ""
    plat = detect_plat(detected_url) if detected_url else "unknown"

    # ━━━ 策略1：移动端分享页解析（全平台通用，反爬低） ━━━
    parsed = await parse_share_url(detected_url or text)
    detail = parsed.to_detail_dict() if parsed.success else {}
    logger.info(
        f"[ResolveShare] 移动端解析: platform={parsed.platform}, success={parsed.success}, "
        f"video_url={'有' if detail.get('video_url') else '无'}, error={parsed.error or '无'}"
    )

    # ━━━ 策略2：抖音专用降级 — API + 真实Cookie ━━━
    aweme_id = _extract_aweme_id(text) or _extract_aweme_id(detected_url)
    if not aweme_id and detected_url:
        from app.core.crawler import resolve_short_url
        resolved = await resolve_short_url(detected_url)
        if resolved:
            aweme_id = _extract_aweme_id(resolved)

    if plat == "douyin" and not detail.get("video_url") and aweme_id:
        logger.info(f"[ResolveShare] 移动端未获取到video_url，尝试API降级 {aweme_id}")
        from app.core.crawler import fetch_video_detail
        from app.config import get_cookie
        api_detail = await fetch_video_detail(aweme_id, bypass_breaker=True) or {}
        if not api_detail.get("video_url"):
            real_cookie = get_cookie()
            if real_cookie:
                api_detail = await fetch_video_detail(
                    aweme_id, cookie_str=real_cookie, bypass_breaker=True
                ) or api_detail
        # 合并：API结果补充移动端缺失的字段
        if api_detail:
            for k, v in api_detail.items():
                if v and not detail.get(k):
                    detail[k] = v

    # ━━━ 准备返回数据 ━━━
    # 对于抖音，尝试导入到本地数据库并提取字幕
    video = None
    transcript = ""
    transcript_source = ""

    if aweme_id:
        # 查找或导入到本地
        existing = await db.execute(select(Video).where(Video.aweme_id == aweme_id))
        video = existing.scalar_one_or_none()

        if not video and detail:
            try:
                import_result = await import_from_search(
                    ImportFromSearchRequest(
                        aweme_id=aweme_id,
                        desc=detail.get("desc", "") or "",
                        cover_url=detail.get("cover_url", "") or "",
                        video_url=detail.get("video_url", "") or "",
                        digg_count=detail.get("digg_count", 0) or 0,
                        comment_count=detail.get("comment_count", 0) or 0,
                        share_count=detail.get("share_count", 0) or 0,
                        collect_count=detail.get("collect_count", 0) or 0,
                        play_count=detail.get("play_count", 0) or 0,
                    ),
                    db,
                )
                vid_id = import_result.get("video_id")
                if vid_id:
                    created = await db.execute(select(Video).where(Video.id == int(vid_id)))
                    video = created.scalar_one_or_none()
            except Exception as e:
                logger.warning(f"[ResolveShare] 导入视频失败: {e}")

        if video:
            # 如果移动端解析拿到了 video_url 但数据库没有，更新
            if detail.get("video_url") and not video.video_url:
                from app.services.entity_ssot_service import upsert_video_ssot
                video = await upsert_video_ssot(
                    db, aweme_id=aweme_id, author_id=video.author_id,
                    video_url=detail["video_url"],
                )
                await db.commit()

            # 检查已有高质量文案缓存（字幕/ASR），有就直接用
            transcript = (video.transcript or "").strip()
            transcript_source = video.transcript_source or ""
            if transcript and transcript_source in ("subtitle", "asr", "whisper"):
                logger.info(f"[ResolveShare] 使用缓存文案: source={transcript_source}, len={len(transcript)}")
            else:
                # 没有高质量缓存 — 只尝试字幕URL（秒级），不走完整extract_transcript（慢）
                transcript = ""
                transcript_source = ""
                if detail.get("subtitle_url") or video.subtitle_url:
                    try:
                        from app.core.subtitle_parser import download_and_parse_subtitle
                        sub_url = detail.get("subtitle_url") or video.subtitle_url
                        sub_text = await download_and_parse_subtitle(sub_url)
                        if sub_text and len(sub_text.strip()) > 5:
                            transcript = sub_text
                            transcript_source = "subtitle"
                            logger.info(f"[ResolveShare] 字幕提取成功: {len(transcript)} 字符")
                    except Exception as e:
                        logger.debug(f"[ResolveShare] 字幕提取失败: {e}")

    # 最终兜底：如果仍没有transcript但有video_url，直接调ASR
    if (not transcript or transcript_source == "desc") and detail.get("video_url") and parsed.content_type == "video":
        logger.info(f"[ResolveShare] 有video_url但无语音文案，直接调ASR转写 ({parsed.platform})")
        try:
            from app.core.dashscope_asr import transcribe_from_url
            asr_text = await transcribe_from_url(detail["video_url"])
            if asr_text and len(asr_text.strip()) > 5:
                transcript = asr_text
                transcript_source = "asr"
                logger.info(f"[ResolveShare] ASR转写成功: {len(transcript)} 字符")
                # 如果有数据库记录，同步更新
                if video:
                    from app.services.entity_ssot_service import upsert_video_ssot
                    await upsert_video_ssot(
                        db, aweme_id=video.aweme_id, author_id=video.author_id,
                        transcript=transcript, transcript_source="asr",
                    )
                    await db.commit()
        except Exception as e:
            logger.warning(f"[ResolveShare] ASR转写失败: {e}")

    desc = detail.get("desc") or parsed.title or ""
    final_transcript = transcript or desc

    return {
        "success": bool(detail) or parsed.success,
        "aweme_id": aweme_id or "",
        "video_id": video.id if video else None,
        "platform": parsed.platform or plat,
        "desc": desc,
        "transcript": final_transcript,
        "transcript_source": transcript_source if transcript else ("mobile_parse" if parsed.success else ""),
        "video_url": detail.get("video_url") or "",
        "cover_url": detail.get("cover_url") or "",
        "author": parsed.author or "",
        "detected_url": detected_url,
    }


@router.get("")
async def list_videos(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    author_id: Optional[int] = None,
    search: Optional[str] = None,
    sort_by: str = "publish_time",
    sort_order: str = "desc",
    independent_monitor: Optional[bool] = None,
    time_filter: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """List videos with filtering, sorting, and pagination."""
    videos, total = await video_service.get_videos(
        db,
        page=page,
        page_size=page_size,
        author_id=author_id,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        independent_monitor=independent_monitor,
        time_filter=time_filter,
    )
    return {
        "items": videos,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": calculate_pages(total, page_size),
    }


@router.delete("/clear-all")
async def clear_all_videos():
    """Delete ALL monitored videos and metrics. Full reset."""
    import asyncio as _aio
    from sqlalchemy import delete as sql_delete
    from app.database import AsyncSessionLocal
    from app.models.video import Video
    from app.models.comment import Comment
    from app.models.metrics import MetricsHistory as MetricsSnapshot
    from fastapi.responses import JSONResponse
    for attempt in range(5):
        try:
            async with AsyncSessionLocal() as fresh_db:
                d_comments = (await fresh_db.execute(sql_delete(Comment))).rowcount
                d_metrics = (await fresh_db.execute(sql_delete(MetricsSnapshot))).rowcount
                d_videos = (await fresh_db.execute(sql_delete(Video))).rowcount
                await fresh_db.commit()
                return {
                    "success": True,
                    "ok": True,
                    "deleted_videos": d_videos,
                    "deleted_comments": d_comments,
                    "deleted_metrics": d_metrics,
                    "message": f"已清除 {d_videos} 个视频、{d_comments} 条评论和 {d_metrics} 条指标记录"
                }
        except Exception as e:
            if "database is locked" in str(e) and attempt < 4:
                await _aio.sleep(2 * (attempt + 1))
            else:
                return JSONResponse(
                    status_code=500,
                    content={
                        "success": False,
                        "ok": False,
                        "message": str(e)[:100]
                    }
                )


@router.delete("/{video_id}")
async def delete_video(
    video_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Delete a single video."""
    result = await db.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    await db.delete(video)
    await db.commit()

    return {"success": True, "message": "视频已删除"}


@router.get("/{video_id}")
async def get_video(video_id: str, db: AsyncSession = Depends(get_db)):
    """Get video details by ID or aweme_id."""
    from app.models.search_result import SearchResult

    # Try as integer ID first
    if video_id.isdigit():
        video = await video_service.get_video(db, int(video_id))
        if video:
            return video

    # Try as aweme_id
    result = await db.execute(
        select(Video).where(Video.aweme_id == video_id)
    )
    video = result.scalar_one_or_none()
    if video:
        return video

    # If not in Video table, check SearchResult and create Video
    sr_result = await db.execute(
        select(SearchResult).where(SearchResult.aweme_id == video_id).order_by(SearchResult.id.desc())
    )
    search_result = sr_result.scalar_one_or_none()
    if not search_result:
        raise HTTPException(status_code=404, detail="Video not found")

    # Create Video from SearchResult
    from app.services.entity_ssot_service import upsert_author_ssot, upsert_video_ssot

    # First ensure author exists
    author = await upsert_author_ssot(
        db,
        sec_uid=search_result.author_sec_uid,
        nickname=search_result.author_nickname,
        avatar_url=search_result.author_avatar_url,
        follower_count=search_result.author_follower_count,
    )
    await db.flush()

    # Create video
    video = await upsert_video_ssot(
        db,
        aweme_id=search_result.aweme_id,
        author_id=author.id,
        desc=search_result.video_desc,
        digg_count=search_result.digg_count,
        comment_count=search_result.comment_count,
        share_count=search_result.share_count,
        collect_count=search_result.collect_count,
        publish_time=search_result.publish_time,
    )
    await db.commit()
    await db.refresh(video)

    return video


@router.get("/{video_id}/metrics")
async def get_video_metrics(
    video_id: int,
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    """Get metrics history for a video (for trend charts)."""
    history = await video_service.get_video_metrics_history(db, video_id, limit)
    return {
        "items": [
            {
                "id": h.id,
                "digg_count": h.digg_count,
                "comment_count": h.comment_count,
                "share_count": h.share_count,
                "collect_count": h.collect_count,
                "play_count": h.play_count,
                "viral_score": h.viral_score,
                "recorded_at": h.recorded_at.isoformat(),
            }
            for h in history
        ]
    }


@router.post("/{video_id}/extract-transcript")
async def extract_transcript(
    video_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Extract transcript/subtitle for a video."""
    result = await db.execute(
        select(Video, Author.nickname)
        .join(Author, Video.author_id == Author.id, isouter=True)
        .where(Video.id == video_id)
    )
    row = result.first()
    if not row:
        raise HTTPException(status_code=404, detail="Video not found")

    video, author_name = row[0], row[1] or ""

    # Already ready: return immediately.
    if _is_strong_transcript_payload(video.transcript or "", video.transcript_source or ""):
        return {
            "success": True,
            "data": {
                "video_id": video.id,
                "task_id": _TRANSCRIPT_VIDEO_TASK.get(video.id),
                "status": "ready",
                "source": video.transcript_source or "",
                "message": "文案已就绪",
            },
        }

    # First, ensure we have fresh URLs (Douyin URLs expire)
    await ensure_fresh_video_url(db, video)

    from app.core.subtitle_parser import download_and_parse_subtitle

    # Quick check: existing subtitle URL
    if video.subtitle_url:
        subtitle_text = await download_and_parse_subtitle(video.subtitle_url)
        if subtitle_text and len(subtitle_text.strip()) > 5:
            transcript_data = await subtitle_service.extract_transcript(db, video, author_name)
            source = transcript_data.get("source", "") or ""
            transcript = transcript_data.get("transcript", "") or ""
            if _is_strong_transcript_payload(transcript, source):
                return {
                    "success": True,
                    "data": {
                        "video_id": video.id,
                        "task_id": _TRANSCRIPT_VIDEO_TASK.get(video.id),
                        "status": "ready",
                        "source": source,
                        "message": "文案提取成功",
                    },
                }

    # No subtitles found - need cloud ASR, run in background
    from app.database import AsyncSessionLocal
    from app.config import settings as app_settings

    # Check if ASR API key is configured
    if not app_settings.asr_api_key:
        return {
            "success": True,
            "data": {
                "video_id": video.id,
                "task_id": None,
                "status": "failed",
                "source": "none",
                "message": "ASR API Key 未配置，请在系统设置中配置 DashScope API Key",
            },
        }

    task_id = _ensure_transcript_task(video.id)

    async def _run_asr(local_task_id: str):
        """Run cloud ASR in background."""
        try:
            _upsert_transcript_task(
                local_task_id,
                video_id=video_id,
                status="processing",
                message="正在通过 ASR 提取文案...",
            )
            async with AsyncSessionLocal() as bg_db:
                result = await bg_db.execute(
                    select(Video).where(Video.id == video_id)
                )
                bg_video = result.scalar_one_or_none()
                if not bg_video:
                    _upsert_transcript_task(
                        local_task_id,
                        video_id=video_id,
                        status="failed",
                        message="视频不存在，无法提取文案",
                    )
                    return

                extracted = await subtitle_service.extract_transcript(bg_db, bg_video, author_name)
                source = (extracted.get("source", "") or "").strip().lower()
                transcript = (extracted.get("transcript", "") or "").strip()
                if _is_strong_transcript_payload(transcript, source):
                    _upsert_transcript_task(
                        local_task_id,
                        video_id=video_id,
                        status="ready",
                        source=source,
                        message="文案提取成功",
                    )
                    return

                _upsert_transcript_task(
                    local_task_id,
                    video_id=video_id,
                    status="failed",
                    source=source or "none",
                    message="未获得有效转写（需要 subtitle/asr）",
                )
        except Exception as e:
            logger.error(f"[TranscriptTask] video={video_id} failed: {e}")
            _upsert_transcript_task(
                local_task_id,
                video_id=video_id,
                status="failed",
                message=f"文案提取异常: {str(e)[:120]}",
            )

    import asyncio
    asyncio.create_task(_run_asr(task_id))

    return {
        "success": True,
        "data": {
            "video_id": video.id,
            "task_id": task_id,
            "status": "processing",
            "source": "processing",
            "message": "文案提取任务已启动",
        },
    }


@router.get("/{video_id}/transcript-status")
async def get_transcript_status(
    video_id: int,
    task_id: Optional[str] = Query(None, description="extract-transcript 返回的 task_id"),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    transcript = (video.transcript or "").strip()
    source = (video.transcript_source or "").strip().lower()
    if _is_strong_transcript_payload(transcript, source):
        return {
            "success": True,
            "data": {
                "video_id": video_id,
                "task_id": task_id or _TRANSCRIPT_VIDEO_TASK.get(video_id),
                "status": "ready",
                "source": source,
                "message": "文案已就绪",
            },
        }

    resolved_task_id = task_id or _TRANSCRIPT_VIDEO_TASK.get(video_id)
    if resolved_task_id:
        task = _TRANSCRIPT_TASKS.get(resolved_task_id)
        if task and int(task.get("video_id", 0) or 0) == video_id:
            return {"success": True, "data": task}

    return {
        "success": True,
        "data": {
            "video_id": video_id,
            "task_id": resolved_task_id,
            "status": "idle",
            "source": source or "none",
            "message": "当前没有进行中的提取任务",
            "updated_at": datetime.utcnow().isoformat(),
        },
    }


@router.post("/{video_id}/download")
async def download_video(
    video_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Start downloading a video."""
    # Ensure fresh URL before downloading
    result = await db.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    if video:
        await ensure_fresh_video_url(db, video)

    task = await download_service.download_video(db, video_id)
    if not task:
        raise HTTPException(status_code=400, detail="Could not start download")
    return {
        "success": True,
        "data": {
            "task_id": task.id,
            "status": task.status,
            "progress": task.progress,
        },
    }


@router.post("/batch-extract")
async def batch_extract_transcript(
    video_ids: List[int],
    db: AsyncSession = Depends(get_db),
):
    """Batch extract transcripts for multiple videos."""
    results = []
    for vid in video_ids[:20]:  # Limit to 20
        try:
            result = await db.execute(
                select(Video, Author.nickname)
                .join(Author, Video.author_id == Author.id, isouter=True)
                .where(Video.id == vid)
            )
            row = result.first()
            if row:
                video, author_name = row[0], row[1] or ""
                data = await subtitle_service.extract_transcript(db, video, author_name)
                results.append({"video_id": vid, "success": True, "source": data["source"]})
            else:
                results.append({"video_id": vid, "success": False, "error": "Not found"})
        except Exception as e:
            results.append({"video_id": vid, "success": False, "error": str(e)})

    return {"results": results}


@router.post("/batch-download")
async def batch_download(
    video_ids: List[int],
    db: AsyncSession = Depends(get_db),
):
    """Batch download multiple videos."""
    results = []
    for vid in video_ids[:10]:  # Limit to 10
        try:
            task = await download_service.download_video(db, vid)
            results.append({
                "video_id": vid,
                "success": task is not None,
                "status": task.status if task else "failed",
            })
        except Exception as e:
            results.append({"video_id": vid, "success": False, "error": str(e)})

    return {"results": results}


@router.put("/{video_id}/monitor")
async def update_video_monitor(
    video_id: int,
    body: VideoMonitorUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update independent monitoring settings for a video."""
    result = await db.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    values = {}
    if body.independent_monitor is not None:
        values["independent_monitor"] = body.independent_monitor
    if body.monitor_interval_minutes is not None:
        values["monitor_interval_minutes"] = max(5, min(1440, body.monitor_interval_minutes))

    if values:
        await upsert_video_ssot(
            db,
            aweme_id=video.aweme_id,
            author_id=video.author_id,
            independent_monitor=values.get("independent_monitor") if "independent_monitor" in values else None,
            monitor_interval_minutes=values.get("monitor_interval_minutes") if "monitor_interval_minutes" in values else None,
        )

    return {
        "success": True,
        "data": {
            "independent_monitor": body.independent_monitor if body.independent_monitor is not None else video.independent_monitor,
            "monitor_interval_minutes": values.get("monitor_interval_minutes", video.monitor_interval_minutes),
        },
    }


@router.post("/{video_id}/refresh")
async def refresh_video(video_id: int, db: AsyncSession = Depends(get_db)):
    """Manually refresh a single video's data (metrics + URLs + viral score).

    Fetches fresh data from Douyin, updates the DB, records a metrics snapshot,
    and recalculates the viral score.
    """
    result = await db.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    # Refresh URLs and metrics via ensure_fresh_video_url (force=True to always try author post list)
    await ensure_fresh_video_url(db, video, force=True)
    video = await upsert_video_ssot(
        db,
        aweme_id=video.aweme_id,
        author_id=video.author_id,
        cover_url=video.cover_url or "",
        video_url=video.video_url or "",
        subtitle_url=video.subtitle_url or "",
        digg_count=video.digg_count or 0,
        comment_count=video.comment_count or 0,
        share_count=video.share_count or 0,
        collect_count=video.collect_count or 0,
        play_count=video.play_count or 0,
    )

    # Record a metrics snapshot for the trend chart
    await video_service.record_metrics_snapshot(db, video)

    # Recalculate viral score
    from app.services.viral_service import calculate_viral_score
    from datetime import datetime
    import json as _json
    scoring = await calculate_viral_score(db, video)
    video = await upsert_video_ssot(
        db,
        aweme_id=video.aweme_id,
        author_id=video.author_id,
        viral_score=scoring["viral_score"],
        viral_level=scoring["viral_level"],
        anomaly_flag=scoring["anomaly_flag"],
        score_detail=_json.dumps(scoring["score_breakdown"], ensure_ascii=False),
        score_updated_at=datetime.utcnow(),
    )

    await db.commit()

    return {
        "success": True,
        "data": {
            "viral_score": video.viral_score,
            "viral_level": video.viral_level,
            "digg_count": video.digg_count,
            "comment_count": video.comment_count,
            "share_count": video.share_count,
            "collect_count": video.collect_count,
            "play_count": video.play_count,
            "updated_at": video.updated_at.isoformat() if video.updated_at else None,
        },
    }


@router.get("/{video_id}/stream")
async def stream_video(video_id: int, db: AsyncSession = Depends(get_db)):
    """Proxy stream a video for frontend preview.

    Automatically refreshes expired Douyin URLs before streaming.
    """
    result = await db.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    # Always refresh URL to ensure it's valid (Douyin URLs expire)
    fresh_url = await ensure_fresh_video_url(db, video)
    if not fresh_url:
        raise HTTPException(status_code=404, detail="No video URL available")

    async def _stream():
        async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
            async with client.stream("GET", fresh_url, headers={
                "User-Agent": "Mozilla/5.0",
                "Referer": "https://www.douyin.com/",
            }) as resp:
                if resp.status_code >= 400:
                    return
                async for chunk in resp.aiter_bytes(65536):
                    yield chunk

    return StreamingResponse(_stream(), media_type="video/mp4")


@router.get("/{video_id}/save")
async def save_video_file(video_id: int, db: AsyncSession = Depends(get_db)):
    """Download a video file to the user's browser (save to local computer).

    If the video was previously downloaded to server, serve the local file.
    Otherwise, proxy-stream directly from Douyin with a download header.
    """
    import os
    from fastapi.responses import FileResponse

    result = await db.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    # Build a clean filename for the download
    import re
    from urllib.parse import quote
    desc_clean = (video.desc or "video")[:40].strip()
    desc_clean = re.sub(r"#\S+", "", desc_clean).strip()
    desc_clean = re.sub(r'[\\/:*?"<>|\s]+', "_", desc_clean).strip("_") or "video"
    filename = f"{desc_clean}_{video.aweme_id}.mp4"
    # RFC 5987 encoded filename for non-ASCII characters
    filename_encoded = quote(filename)
    content_disp = f"attachment; filename*=UTF-8''{filename_encoded}"

    # Strategy 1: Serve from local file if already downloaded
    if video.download_path and os.path.isfile(video.download_path):
        return FileResponse(
            video.download_path,
            media_type="video/mp4",
            headers={"Content-Disposition": content_disp},
        )

    # Strategy 2: Check if the file exists in downloads dir by aweme_id
    from app.config import settings
    fallback_path = os.path.join(settings.download_dir, f"{video.aweme_id}.mp4")
    if os.path.isfile(fallback_path):
        return FileResponse(
            fallback_path,
            media_type="video/mp4",
            headers={"Content-Disposition": content_disp},
        )

    # Strategy 3: Proxy-stream from Douyin with fresh URL
    fresh_url = await ensure_fresh_video_url(db, video)
    if not fresh_url:
        raise HTTPException(status_code=404, detail="No video URL available")

    async def _download_stream():
        async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
            async with client.stream("GET", fresh_url, headers={
                "User-Agent": "Mozilla/5.0",
                "Referer": "https://www.douyin.com/",
            }) as resp:
                async for chunk in resp.aiter_bytes(65536):
                    yield chunk

    return StreamingResponse(
        _download_stream(),
        media_type="video/mp4",
        headers={"Content-Disposition": content_disp},
    )


# ═══════════════════════════════════════════════════════════════════════════
# Import from Search Results
# ═══════════════════════════════════════════════════════════════════════════

@router.post("/import-from-search")
async def import_from_search(
    body: ImportFromSearchRequest,
    db: AsyncSession = Depends(get_db),
):
    """Import a search result into the video library.

    If the video (by aweme_id) already exists, returns its ID immediately.
    Otherwise, creates a stub Author (if needed) and Video record using
    the search result metadata, then asynchronously fetches fresh video
    detail (watermark-free URL, subtitle URL) from Douyin.

    The frontend can then navigate to /videos/{id} for the full detail
    experience (player, transcript, comments, etc.).
    """
    if not body.aweme_id:
        raise HTTPException(status_code=400, detail="aweme_id is required")

    # ── 1. Upsert Author (SSOT) ──
    author_sec_uid = (body.author_sec_uid or "").strip() or f"unknown_{body.aweme_id}"
    author_obj = await upsert_author_ssot(
        db,
        sec_uid=author_sec_uid,
        nickname=body.author_nickname or "未知博主",
        avatar_url=body.author_avatar_url or "",
        follower_count=body.author_follower_count or 0,
        group_name="搜索导入",
        is_monitoring=False,
    )

    # ── 2. Upsert Video (SSOT) ──
    publish_dt = None
    if body.publish_time:
        try:
            ts = body.publish_time if body.publish_time > 1e10 else body.publish_time * 1000
            publish_dt = datetime.utcfromtimestamp(ts / 1000)
        except Exception:
            pass

    existed = bool((await db.execute(select(Video.id).where(Video.aweme_id == body.aweme_id))).scalar_one_or_none())
    video = await upsert_video_ssot(
        db,
        aweme_id=body.aweme_id,
        author_id=author_obj.id,
        desc=body.desc or "",
        cover_url=body.cover_url or "",
        video_url=body.video_url or "",
        duration=body.duration or 0,
        digg_count=body.digg_count or 0,
        comment_count=body.comment_count or 0,
        share_count=body.share_count or 0,
        collect_count=body.collect_count or 0,
        play_count=body.play_count or 0,
        publish_time=publish_dt,
    )
    video_id = video.id
    await db.commit()

    logger.info(f"[ImportSearch] Upserted video #{video_id} for aweme_id={body.aweme_id}")

    # ── 4. Background: fetch fresh detail (watermark-free URL, subtitle) ──
    import asyncio
    from app.database import AsyncSessionLocal
    from app.core.crawler import fetch_video_detail

    async def _fetch_detail():
        try:
            detail = await fetch_video_detail(body.aweme_id)
            if not detail:
                logger.warning(f"[ImportSearch] Could not fetch detail for {body.aweme_id}")
                return
            async with AsyncSessionLocal() as bg_db:
                result = await bg_db.execute(
                    select(Video).where(Video.id == video_id)
                )
                v = result.scalar_one_or_none()
                if not v:
                    return
                await upsert_video_ssot(
                    bg_db,
                    aweme_id=v.aweme_id,
                    author_id=v.author_id,
                    desc=detail.get("desc", "") or v.desc,
                    cover_url=detail.get("cover_url", "") or "",
                    video_url=detail.get("video_url", "") or "",
                    duration=detail.get("duration", 0) or v.duration or 0,
                    digg_count=detail.get("digg_count", 0) or 0,
                    comment_count=detail.get("comment_count", 0) or 0,
                    share_count=detail.get("share_count", 0) or 0,
                    collect_count=detail.get("collect_count", 0) or 0,
                    play_count=detail.get("play_count", 0) or 0,
                    subtitle_url=detail.get("subtitle_url", "") or "",
                )
                await bg_db.commit()
                logger.info(f"[ImportSearch] Fetched detail for video #{video_id}")
        except Exception as e:
            logger.error(f"[ImportSearch] Background fetch error for {body.aweme_id}: {e}")

    asyncio.create_task(_fetch_detail())

    return {
        "success": True,
        "video_id": video_id,
        "existed": existed,
        "message": "视频已归并到作品详情，正在后台获取详细信息",
    }


# ═══════════════════════════════════════════════════════════════════════════
# Comments
# ═══════════════════════════════════════════════════════════════════════════

_COMMENT_CACHE_HOURS = 2  # re-fetch if older than this


@router.get("/{video_id}/comments")
async def get_video_comments(
    video_id: int,
    refresh: bool = Query(False, description="Force re-fetch from Douyin"),
    db: AsyncSession = Depends(get_db),
):
    """Get comments for a video. Fetches from Douyin on first request, then caches.

    Returns top-level comments with nested replies, sorted by digg_count desc.
    """
    from datetime import datetime, timedelta
    from app.models.comment import Comment
    from app.services.comment_service import fetch_and_store_comments

    result = await db.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    # Check if we need to fetch
    need_fetch = refresh or video.comments_fetched_at is None
    if not need_fetch and video.comments_fetched_at:
        age = datetime.utcnow() - video.comments_fetched_at
        if age > timedelta(hours=_COMMENT_CACHE_HOURS):
            need_fetch = True

    if need_fetch:
        await fetch_and_store_comments(db, video, force=True)
        await db.commit()

    # Query from DB: top-level comments sorted by digg_count desc
    top_result = await db.execute(
        select(Comment)
        .where(Comment.video_id == video.id, Comment.parent_comment_id.is_(None))
        .order_by(Comment.digg_count.desc())
    )
    top_comments = list(top_result.scalars().all())

    # Query all replies for this video
    reply_result = await db.execute(
        select(Comment)
        .where(Comment.video_id == video.id, Comment.parent_comment_id.isnot(None))
        .order_by(Comment.digg_count.desc())
    )
    all_replies = list(reply_result.scalars().all())

    # Group replies by parent
    reply_map: dict = {}
    for r in all_replies:
        reply_map.setdefault(r.parent_comment_id, []).append(r)

    # Build response
    def _comment_to_dict(c: Comment) -> dict:
        return {
            "comment_id": c.comment_id,
            "text": c.text,
            "user_nickname": c.user_nickname,
            "user_sec_uid": c.user_sec_uid,
            "digg_count": c.digg_count,
            "reply_count": c.reply_count,
            "create_time": c.create_time.isoformat() if c.create_time else None,
        }

    comments_out = []
    for c in top_comments:
        item = _comment_to_dict(c)
        replies = reply_map.get(c.comment_id, [])
        item["replies"] = [_comment_to_dict(r) for r in replies]
        comments_out.append(item)

    return {
        "total": len(top_comments),
        "total_with_replies": len(top_comments) + len(all_replies),
        "fetched_at": video.comments_fetched_at.isoformat() if video.comments_fetched_at else None,
        "comments": comments_out,
    }
