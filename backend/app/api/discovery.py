"""Discovery API routes - Douyin keyword search, author/video discovery."""

import asyncio
import json
import logging
import time
import uuid
from datetime import datetime, date
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional, List, Dict
from sqlalchemy import select, delete as sql_delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, AsyncSessionLocal
from app.models.author import Author
from app.models.search_keyword import SearchKeyword
from app.models.search_snapshot import SearchSnapshot
from app.models.search_result import SearchResult


# ═══════════════════════════════════════════════════════════════════════════
# Background Task Progress Tracker
# ═══════════════════════════════════════════════════════════════════════════

_task_progress: Dict[str, dict] = {}
_MAX_TASK_HISTORY = 20


def _create_task(task_type: str, total: int) -> str:
    task_id = f"{task_type}_{uuid.uuid4().hex[:8]}"
    _task_progress[task_id] = {
        "task_id": task_id,
        "type": task_type,
        "total": total,
        "done": 0,
        "failed": 0,
        "status": "running",
        "message": "",
        "started_at": time.time(),
        "updated_at": time.time(),
    }
    if len(_task_progress) > _MAX_TASK_HISTORY:
        oldest = sorted(_task_progress.keys(), key=lambda k: _task_progress[k].get("started_at", 0))
        for k in oldest[:len(_task_progress) - _MAX_TASK_HISTORY]:
            if _task_progress[k].get("status") != "running":
                _task_progress.pop(k, None)
    return task_id


def _update_task(task_id: str, done: int = None, failed: int = None,
                 status: str = None, message: str = None):
    if task_id not in _task_progress:
        return
    t = _task_progress[task_id]
    if done is not None:
        t["done"] = done
    if failed is not None:
        t["failed"] = failed
    if status is not None:
        t["status"] = status
    if message is not None:
        t["message"] = message
    t["updated_at"] = time.time()


class _SafeEncoder(json.JSONEncoder):
    """JSON encoder that handles datetime and other non-serializable types."""
    def default(self, obj):
        if isinstance(obj, (datetime, date)):
            return obj.isoformat()
        return super().default(obj)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/discovery", tags=["discovery"])


async def _persist_search_with_retry(keyword: str, search_type: str, items: list, max_retries: int = 3) -> Optional[int]:
    """Persist search results with retry + exponential backoff. Returns snapshot_id or None."""
    import asyncio
    from app.services.search_persist_service import persist_search_results
    for attempt in range(max_retries):
        try:
            async with AsyncSessionLocal() as persist_db:
                kw_result = await persist_db.execute(
                    select(SearchKeyword).where(SearchKeyword.keyword == keyword)
                )
                kw = kw_result.scalar_one_or_none()
                snapshot = await persist_search_results(
                    persist_db,
                    keyword_text=keyword,
                    search_type=search_type,
                    all_items=items,
                    keyword_id=kw.id if kw else None,
                )
                await persist_db.commit()
                logger.info(f"Persist OK: keyword='{keyword}', snapshot_id={snapshot.id}, items={len(items)}")
                return snapshot.id
        except Exception as e:
            wait = 2 ** attempt
            logger.warning(f"Persist attempt {attempt+1}/{max_retries} failed: {e}, retry in {wait}s")
            if attempt < max_retries - 1:
                await asyncio.sleep(wait)
    logger.error(f"Persist search results FAILED after {max_retries} attempts for keyword='{keyword}'")
    return None


async def _run_post_search_hooks_bg(keyword: str, all_items: list, snapshot_id: int, task_id: str):
    """Run all post-search hooks as a background coroutine (not an SSE generator).

    Progress is written to _task_progress[task_id] so it survives page navigation.
    """
    total_steps = 7

    import asyncio

    def _emit(step, label, status="running", **extra):
        _update_task(task_id, done=step, message=label)

    await asyncio.sleep(0)  # yield control to event loop

    try:
        await _run_post_search_hooks_impl(keyword, all_items, snapshot_id, task_id, total_steps, _emit)
    except Exception as top_err:
        logger.error(f"[PostSearch BG] Top-level failure: {top_err}", exc_info=True)
        _update_task(task_id, status="failed", message=f"后台处理异常: {top_err}")


async def _run_post_search_hooks_impl(keyword, all_items, snapshot_id, task_id, total_steps, _emit):
    # 1) Analyze snapshot (discover/update authors)
    _emit(1, "分析搜索快照")
    try:
        from app.services.discovery_analysis_service import analyze_snapshot
        async with AsyncSessionLocal() as db1:
            await analyze_snapshot(db1, snapshot_id)
            await db1.commit()
            logger.info(f"[PostSearch] Snapshot {snapshot_id} analyzed")
    except Exception as ae:
        logger.error(f"[PostSearch] Analysis failed: {ae}")
    _emit(1, "分析搜索快照", "done")

    # 2) Auto-collect SEO keywords (hashtags + description high-freq words)
    _emit(2, "收集SEO关键词")
    try:
        import re as _re
        from app.api.seo_library import persist_seo_keywords_from_search
        hashtags = set()
        word_counts: dict[str, int] = {}
        _stop_words = {
            "可以", "没有", "就是", "什么", "我们", "他们", "你们", "这个", "那个",
            "一个", "不是", "已经", "但是", "还是", "因为", "所以", "如果", "虽然",
            "非常", "真的", "其实", "应该", "怎么", "为什么", "这样", "那样", "自己",
            "知道", "时候", "开始", "现在", "今天", "然后", "一下", "大家", "关注",
            "视频", "一起", "抖音", "直播",
        }
        for item in all_items:
            desc = item.get("desc", "") or ""
            for tag in _re.findall(r"#([^\s#]+)", desc):
                if 2 <= len(tag) <= 30:
                    hashtags.add(tag)
            clean_desc = _re.sub(r"#[^\s#]+", "", desc)
            clean_desc = _re.sub(r"@[^\s@]+", "", clean_desc)
            for seg in _re.findall(r"[\u4e00-\u9fff]{2,8}", clean_desc):
                if seg not in _stop_words:
                    word_counts[seg] = word_counts.get(seg, 0) + 1

        top_desc_keywords = [
            {"word": w, "count": c}
            for w, c in sorted(word_counts.items(), key=lambda x: -x[1])[:50]
            if c >= 2
        ]

        async with AsyncSessionLocal() as db2:
            await persist_seo_keywords_from_search(
                db2,
                search_keyword=keyword,
                hashtags=list(hashtags),
                description_keywords=top_desc_keywords,
            )
            await db2.commit()
            logger.info(f"[PostSearch] SEO collected: {len(hashtags)} hashtags, {len(top_desc_keywords)} desc keywords")
    except Exception as seo_e:
        logger.warning(f"[PostSearch] SEO keyword auto-collect failed: {seo_e}")
    _emit(2, "收集SEO关键词", "done")

    # 3-5) Two-layer funnel: author Top% → fetch works → work Top% → extract → LLM
    _emit(3, "智能漏斗评价")
    funnel_summary = {}
    try:
        from app.services.demand_profile_service import get_active_profile
        from app.services.author_funnel_service import run_full_funnel
        from app.services.cookie_pool_service import get_best_cookie_for_monitor

        async with AsyncSessionLocal() as db_funnel:
            profile = await get_active_profile(db_funnel)
            cookie = await get_best_cookie_for_monitor(db_funnel)

            async def _funnel_progress(step_name, label, **kw):
                t = _task_progress.get(task_id)
                if t and t.get("status") == "cancelled":
                    raise RuntimeError("Task cancelled by user")

                step_map = {
                    "layer1_done": 3,
                    "fetching_works": 4,
                    "layer2_done": 4,
                    "data_extraction": 4,
                    "llm_eval": 5,
                }
                s = step_map.get(step_name, 3)
                _emit(s, label)
                logger.info(f"[Funnel progress] {step_name}: {label}")

            funnel_summary = await run_full_funnel(
                db_funnel, all_items, profile, cookie_str=cookie,
                progress_callback=_funnel_progress,
            )
            await db_funnel.commit()

        sa = funnel_summary.get("authors_selected", 0)
        sw = funnel_summary.get("works_selected", 0)
        ev = funnel_summary.get("works_evaluated", 0)
        logger.info(
            f"[PostSearch] Funnel complete: {sa} authors, {sw} works selected, {ev} evaluated"
        )
    except Exception as funnel_err:
        logger.error(f"[PostSearch] Funnel pipeline failed: {funnel_err}")
    _emit(5, f"智能评价完成 (作者{funnel_summary.get('authors_selected', 0)}, 作品{funnel_summary.get('works_evaluated', 0)})", "done")

    # 6) Auto-collect quality works to viral library
    _emit(6, f"爆款素材收集 (0/{len(all_items)})")
    try:
        from app.utils.helpers import estimate_viral_level, compute_weighted_engagement
        from app.services.viral_asset_service import collect_from_search_item
        async with AsyncSessionLocal() as db6:
            collected = 0
            for idx, item in enumerate(all_items):
                aweme_id = item.get("aweme_id", "")
                if not aweme_id:
                    continue

                _stats = item.get("statistics") or item.get("stats") or {}
                digg = _stats.get("digg_count", 0) or item.get("digg_count", 0) or 0
                comment = _stats.get("comment_count", 0) or item.get("comment_count", 0) or 0
                share = _stats.get("share_count", 0) or item.get("share_count", 0) or 0
                collect_cnt = _stats.get("collect_count", 0) or item.get("collect_count", 0) or 0

                level = estimate_viral_level(digg, comment, share, collect_cnt)
                if level in ("normal", "rising"):
                    continue

                eng = compute_weighted_engagement(digg, comment, share, collect_cnt)

                _author = item.get("author") or {}
                _a_uid = _author.get("sec_uid", "") or item.get("author_sec_uid", "")
                _a_nick = _author.get("nickname", "") or item.get("author_nickname", "")

                try:
                    await collect_from_search_item(
                        db=db6,
                        aweme_id=aweme_id,
                        desc=item.get("desc", "")[:200] or "",
                        cover_url=item.get("cover_url", "") or "",
                        duration=item.get("duration", 0) or 0,
                        author_nickname=_a_nick,
                        author_sec_uid=_a_uid,
                        digg_count=digg,
                        comment_count=comment,
                        share_count=share,
                        collect_count=collect_cnt,
                        play_count=item.get("play_count", 0) or 0,
                        viral_level=level,
                        viral_score=eng,
                        notes=f"auto-collected from search '{keyword}' (level={level})",
                    )
                    collected += 1
                except Exception:
                    pass

                if (idx + 1) % 20 == 0:
                    _emit(6, f"爆款素材收集 ({idx + 1}/{len(all_items)})")

            if collected > 0:
                await db6.commit()
                logger.info(f"[PostSearch] Auto-collected {collected} viral assets from search '{keyword}'")
    except Exception as vc_err:
        logger.error(f"[PostSearch] Viral auto-collect failed: {vc_err}")
    _emit(6, "爆款素材收集", "done")

    # 7) Notify search completion
    _emit(7, "发送完成通知")
    try:
        from app.services.notification_service import emit_notification
        async with AsyncSessionLocal() as db7:
            unique_authors = len({
                (it.get("author") or {}).get("sec_uid", "") or it.get("author_sec_uid", "")
                for it in all_items
                if (it.get("author") or {}).get("sec_uid") or it.get("author_sec_uid")
            })
            await emit_notification(
                db7,
                type="search_complete",
                title=f"搜索完成: {keyword}",
                message=f"共获取 {len(all_items)} 条结果，涉及 {unique_authors} 位博主",
                level="info",
            )
            await db7.commit()
            logger.info(f"[PostSearch] Notification sent for keyword='{keyword}'")
    except Exception as ne:
        logger.warning(f"[PostSearch] Notification failed: {ne}")
    _update_task(task_id, done=total_steps, status="completed",
                 message=f"搜索后处理完成: {len(all_items)} 条结果")


class AddAuthorRequest(BaseModel):
    sec_uid: str
    group_name: Optional[str] = ""
    nickname: Optional[str] = ""
    avatar_url: Optional[str] = ""
    signature: Optional[str] = ""
    follower_count: Optional[int] = 0
    unique_id: Optional[str] = ""


class AddVideoRequest(BaseModel):
    """Add a video from search results into monitoring.

    Requires sec_uid of the author (will be auto-added if not monitored).
    """
    sec_uid: str
    group_name: Optional[str] = ""
    nickname: Optional[str] = ""
    avatar_url: Optional[str] = ""
    follower_count: Optional[int] = 0


@router.get("/search")
async def search_douyin(
    keyword: str = Query(..., min_length=1, description="Search keyword"),
    search_type: str = Query("general", description="general / video / user"),
    sort_type: int = Query(0, ge=0, le=2, description="0=综合 1=最多点赞 2=最新发布"),
    publish_time: int = Query(0, description="0=不限 1=一天内 7=一周内 182=半年内"),
    duration: int = Query(0, ge=0, le=3, description="0=不限 1=<1min 2=1-5min 3=>5min"),
    count: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Search Douyin for content/videos/users by keyword with filters."""
    from app.core.crawler import search_douyin as crawl_search

    try:
        result = await crawl_search(
            keyword,
            search_type=search_type,
            sort_type=sort_type,
            publish_time=publish_time,
            duration=duration,
            count=count,
            offset=offset,
        )

        # Enrich with database author data
        sec_uids = set()
        for item in result.get("items", []):
            rt = item.get("_result_type", "")
            if rt == "user":
                sec_uids.add(item.get("sec_uid", ""))
            elif rt == "video":
                author = item.get("author")
                if author:
                    sec_uids.add(author.get("sec_uid", ""))

        author_map = {}
        if sec_uids:
            db_result = await db.execute(
                select(Author).where(Author.sec_uid.in_(sec_uids))
            )
            for author in db_result.scalars():
                author_map[author.sec_uid] = author
            logger.info(f"Enriched {len(author_map)}/{len(sec_uids)} authors from database")

        for item in result.get("items", []):
            rt = item.get("_result_type", "")
            if rt == "user":
                sec_uid = item.get("sec_uid", "")
                if sec_uid in author_map:
                    db_author = author_map[sec_uid]
                    item["follower_count"] = db_author.follower_count
                    item["aweme_count"] = db_author.aweme_count
                    item["total_favorited"] = db_author.total_favorited
                    item["is_monitored"] = db_author.is_monitoring
                else:
                    item["is_monitored"] = False
            elif rt == "video":
                author = item.get("author")
                if author:
                    sec_uid = author.get("sec_uid", "")
                    if sec_uid in author_map:
                        db_author = author_map[sec_uid]
                        author["follower_count"] = db_author.follower_count
                        author["aweme_count"] = db_author.aweme_count
                        author["total_favorited"] = db_author.total_favorited
                        author["is_monitored"] = db_author.is_monitoring
                    else:
                        author["is_monitored"] = False

        return {
            "success": True,
            "keyword": keyword,
            "type": search_type,
            "sort_type": sort_type,
            "publish_time": publish_time,
            "duration": duration,
            "items": result.get("items", []),
            "has_more": result.get("has_more", False),
            "cursor": result.get("cursor", 0),
        }
    except Exception as e:
        logger.error(f"Search failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"搜索失败: {str(e)}")


@router.get("/search/cooldown")
async def search_cooldown_status():
    """Check remaining cooldown seconds before next search is allowed."""
    from app.services.search_throttle import throttle
    return throttle.status()


@router.get("/search/stream")
async def search_douyin_stream(
    keyword: str = Query(..., min_length=1, description="Search keyword"),
    search_type: str = Query("video", description="video"),
    sort_type: int = Query(0, ge=0, le=2, description="0=综合 1=最多点赞 2=最新发布"),
    publish_time: int = Query(0, description="0=不限 1=一天内 7=一周内 182=半年内"),
    duration: int = Query(0, ge=0, le=3, description="0=不限 1=<1min 2=1-5min 3=>5min"),
    count: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
):
    """Stream search results via Server-Sent Events (SSE).

    Events:
      - event: page  -> { page, items, total_so_far, has_more }
      - event: sorted -> { total, top: [...] }
      - event: done  -> { done: true, total }
      - event: error -> { error: string }
      - event: info  -> { message: string }
    """
    from app.services.search_throttle import throttle

    acquired = await throttle.acquire(manual=True, timeout=0)
    if acquired is None:
        remaining = round(throttle.remaining) or round(throttle.cooldown)
        busy_msg = f"（当前正在搜索: {throttle.current_keyword}）" if throttle.is_busy else ""
        raise HTTPException(
            status_code=429,
            detail=f"搜索冷却中，请等待 {remaining} 秒后再试{busy_msg}",
        )
    throttle.mark_start(acquired, keyword)

    from app.core.crawler import search_videos_stream

    # Pre-load monitored sec_uids using a short-lived session (release immediately)
    monitored_sec_uids = set()
    try:
        async with AsyncSessionLocal() as _preload_db:
            db_result = await _preload_db.execute(select(Author.sec_uid))
            for row in db_result.scalars():
                monitored_sec_uids.add(row)
    except Exception as e:
        throttle.release(acquired, success=False)
        raise HTTPException(status_code=500, detail=f"数据库预加载失败: {e}")

    # ── Determine search strategy ──
    # HTTP API search is faster (~2s) but requires real user cookies.
    # Playwright browser search is slower (~15s) but works as fallback.
    # Guest cookies cannot access Douyin search (redirects to /jingxuan).
    use_playwright = True  # default fallback
    has_user_cookie = False
    cookie_db_session = None  # 用于传递给search_videos_stream
    try:
        from app.services.cookie_pool_service import get_best_cookie_for_search_with_id
        cookie_db_session = AsyncSessionLocal()  # 创建session供搜索使用
        _ck_str, _ck_id, _ck_phone = await get_best_cookie_for_search_with_id(cookie_db_session)
        has_user_cookie = _ck_id > 0  # id > 0 means from cookie pool (real user)
    except Exception:
        if cookie_db_session:
            await cookie_db_session.close()
            cookie_db_session = None
        pass

    if has_user_cookie:
        # Use HTTP API (faster, ~2s, uses real user cookie with a_bogus signing)
        use_playwright = False
        logger.info(f"[SearchStream] Using HTTP API search for '{keyword}' (user cookie #{_ck_id})")
    else:
        # Still try Playwright, but it may fail for guest cookies
        logger.info(f"[SearchStream] No user cookie, trying Playwright for '{keyword}'")

    async def event_generator():
        all_items_for_persist: list = []

        if use_playwright:
            # ── Path A: Playwright STREAMING via thread → asyncio.Queue ──
            # Uses loop.call_soon_threadsafe() to push data from the Playwright
            # thread into an asyncio.Queue that the SSE generator awaits.
            import asyncio
            import threading
            from app.services.playwright_search_service import playwright_search_stream
            from app.services.cookie_pool_service import get_best_cookie_for_search

            loop = asyncio.get_event_loop()
            aqueue: asyncio.Queue = asyncio.Queue()
            async with AsyncSessionLocal() as _cookie_db:
                cookie_str = await get_best_cookie_for_search(_cookie_db) or ""

            def _run_playwright_stream():
                """Run Playwright stream in a separate thread with its own event loop.
                Uses call_soon_threadsafe to push data into the main loop's asyncio.Queue."""
                try:
                    async def _inner():
                        async for page_data in playwright_search_stream(
                            keyword, cookie_str, max_pages=15, sort_type=sort_type,
                        ):
                            loop.call_soon_threadsafe(aqueue.put_nowait, page_data)
                    asyncio.run(_inner())
                except Exception as e:
                    logger.error(f"[SearchStream] Playwright thread error: {e}", exc_info=True)
                    loop.call_soon_threadsafe(
                        aqueue.put_nowait,
                        {"error": True, "message": f"浏览器搜索失败: {e}"}
                    )
                finally:
                    loop.call_soon_threadsafe(aqueue.put_nowait, None)

            # Start Playwright in background thread
            pw_thread = threading.Thread(target=_run_playwright_stream, daemon=True)
            pw_thread.start()

            # Send info event so frontend shows "using browser search"
            yield f"event: info\ndata: {json.dumps({'message': '正在启动浏览器搜索引擎...'}, ensure_ascii=False)}\n\n"

            # Consume from asyncio.Queue with timeout protection.
            # Without timeouts, if Playwright hangs (browser stuck, network blocked),
            # the SSE generator blocks forever and the frontend shows infinite spinner.
            _CHUNK_TIMEOUT = 30   # Max seconds to wait for one chunk of data
            _TOTAL_TIMEOUT = 360  # Max seconds (includes captcha waiting time)
            _total_elapsed = 0.0

            while True:
                try:
                    page_data = await asyncio.wait_for(aqueue.get(), timeout=_CHUNK_TIMEOUT)
                except asyncio.TimeoutError:
                    _total_elapsed += _CHUNK_TIMEOUT
                    if _total_elapsed >= _TOTAL_TIMEOUT:
                        logger.warning(f"[SearchStream] Total timeout ({_TOTAL_TIMEOUT}s) — aborting search")
                        yield f"event: error\ndata: {json.dumps({'error': '搜索超时，浏览器可能被抖音限流。请稍后重试或更换 Cookie。'}, ensure_ascii=False)}\n\n"
                        break
                    # Send heartbeat so frontend knows connection is alive
                    yield f"event: info\ndata: {json.dumps({'message': f'浏览器搜索中，请稍候...（已等待 {int(_total_elapsed)}s）'}, ensure_ascii=False)}\n\n"
                    continue

                # Reset timeout counter on successful data
                _total_elapsed = 0.0

                if page_data is None:
                    break  # Stream finished

                if page_data.get("done"):
                    yield f"event: done\ndata: {json.dumps(page_data, ensure_ascii=False, cls=_SafeEncoder)}\n\n"
                    break

                if page_data.get("cookie_expired"):
                    yield f"event: cookie_expired\ndata: {json.dumps({'cookie_expired': True, 'message': page_data.get('message', 'Cookie 已失效，请刷新')}, ensure_ascii=False, cls=_SafeEncoder)}\n\n"
                    continue

                if page_data.get("captcha_required"):
                    yield f"event: captcha_required\ndata: {json.dumps({'captcha_required': True, 'message': page_data.get('message', '需要手动验证')}, ensure_ascii=False, cls=_SafeEncoder)}\n\n"
                    continue

                if page_data.get("info"):
                    yield f"event: info\ndata: {json.dumps({'message': page_data.get('message', '')}, ensure_ascii=False, cls=_SafeEncoder)}\n\n"
                    continue

                if page_data.get("error"):
                    yield f"event: error\ndata: {json.dumps({'error': page_data.get('message', '搜索失败')}, ensure_ascii=False, cls=_SafeEncoder)}\n\n"
                    continue

                # Save to database immediately and return DB records
                from app.services.search_video_persist import persist_video_item
                from app.core.arq_tasks import enqueue_author_refresh
                db_items = []
                author_sec_uids = set()
                async with AsyncSessionLocal() as persist_db:
                    for item in page_data.get("items", []):
                        db_record = await persist_video_item(persist_db, item)
                        if db_record:
                            db_items.append(db_record)
                            # Collect author sec_uids for background refresh
                            if item.get("author", {}).get("sec_uid"):
                                author_sec_uids.add(item["author"]["sec_uid"])
                    await persist_db.commit()

                # Enqueue tasks to fetch complete author info (only if enabled)
                from app.config import settings as _app_settings
                if _app_settings.search_auto_refresh and author_sec_uids:
                    for sec_uid in author_sec_uids:
                        await enqueue_author_refresh(sec_uid, priority=50)

                all_items_for_persist.extend(page_data.get("items", []))

                # Return database records instead of raw search results
                page_data["items"] = db_items
                yield f"event: page\ndata: {json.dumps(page_data, ensure_ascii=False, cls=_SafeEncoder)}\n\n"

            pw_thread.join(timeout=5)

        else:
            # ── Path B: Normal httpx streaming (fast path) ──
            try:
                async for page_data in search_videos_stream(
                    keyword=keyword,
                    sort_type=sort_type,
                    publish_time=publish_time,
                    duration=duration,
                    count=count,
                    offset=offset,
                    db=cookie_db_session,  # 传入Cookie池数据库session
                ):
                    if page_data.get("done"):
                        yield f"event: done\ndata: {json.dumps(page_data, ensure_ascii=False, cls=_SafeEncoder)}\n\n"
                        break

                    if page_data.get("error"):
                        yield f"event: error\ndata: {json.dumps({'error': page_data.get('message', '搜索失败')}, ensure_ascii=False, cls=_SafeEncoder)}\n\n"
                        continue

                    if page_data.get("info"):
                        yield f"event: info\ndata: {json.dumps({'message': page_data.get('message', '')}, ensure_ascii=False, cls=_SafeEncoder)}\n\n"
                        continue

                    if page_data.get("captcha_required"):
                        yield f"event: captcha_required\ndata: {json.dumps({'captcha_required': True, 'message': page_data.get('message', '需要手动验证')}, ensure_ascii=False, cls=_SafeEncoder)}\n\n"
                        continue

                    if page_data.get("cookie_expired"):
                        yield f"event: cookie_expired\ndata: {json.dumps({'cookie_expired': True, 'message': page_data.get('message', 'Cookie 已失效')}, ensure_ascii=False, cls=_SafeEncoder)}\n\n"
                        continue

                    # Save to database immediately and return DB records
                    from app.services.search_video_persist import persist_video_item
                    from app.core.arq_tasks import enqueue_author_refresh
                    db_items = []
                    author_sec_uids = set()
                    async with AsyncSessionLocal() as persist_db:
                        for item in page_data.get("items", []):
                            db_record = await persist_video_item(persist_db, item)
                            if db_record:
                                db_items.append(db_record)
                                # Collect author sec_uids for background refresh
                                if item.get("author", {}).get("sec_uid"):
                                    author_sec_uids.add(item["author"]["sec_uid"])
                        await persist_db.commit()

                    # Enqueue tasks to fetch complete author info (only if enabled)
                    from app.config import settings as _app_settings
                    if _app_settings.search_auto_refresh and author_sec_uids:
                        for sec_uid in author_sec_uids:
                            await enqueue_author_refresh(sec_uid, priority=50)

                    all_items_for_persist.extend(page_data.get("items", []))

                    # Return database records instead of raw search results
                    page_data["items"] = db_items
                    yield f"event: page\ndata: {json.dumps(page_data, ensure_ascii=False, cls=_SafeEncoder)}\n\n"

            except Exception as e:
                logger.error(f"SSE search stream error: {e}", exc_info=True)
                yield f"event: error\ndata: {json.dumps({'error': str(e)}, ensure_ascii=False, cls=_SafeEncoder)}\n\n"

        # Sort all results by weighted engagement and emit sorted list
        if all_items_for_persist:
            from app.utils.helpers import compute_weighted_engagement as _cwe_sort
            for item in all_items_for_persist:
                _st = item.get("statistics") or item.get("stats") or {}
                item["_weighted_eng"] = _cwe_sort(
                    _st.get("digg_count", 0) or item.get("digg_count", 0) or 0,
                    _st.get("comment_count", 0) or item.get("comment_count", 0) or 0,
                    _st.get("share_count", 0) or item.get("share_count", 0) or 0,
                    _st.get("collect_count", 0) or item.get("collect_count", 0) or 0,
                )
            all_items_for_persist.sort(key=lambda x: x.get("_weighted_eng", 0), reverse=True)

            sorted_summary = [
                {
                    "aweme_id": it.get("aweme_id", ""),
                    "desc": (it.get("desc") or "")[:80],
                    "author_nickname": (it.get("author") or {}).get("nickname", "") or it.get("author_nickname", ""),
                    "weighted_engagement": it.get("_weighted_eng", 0),
                    "digg_count": (it.get("statistics") or it.get("stats") or {}).get("digg_count", 0) or it.get("digg_count", 0),
                    "comment_count": (it.get("statistics") or it.get("stats") or {}).get("comment_count", 0) or it.get("comment_count", 0),
                }
                for it in all_items_for_persist[:50]
            ]
            yield f"event: sorted\ndata: {json.dumps({'total': len(all_items_for_persist), 'top': sorted_summary}, ensure_ascii=False, cls=_SafeEncoder)}\n\n"

        # ── Release search throttle early ──
        # Playwright search is done; release the slot so other searches can start.
        # Post-search hooks only use DB + LLM, not Playwright.
        _throttle_released[0] = True
        throttle.release(acquired, success=True)

        # Persist search results and launch post-search hooks via RQ
        import asyncio as _asyncio
        if all_items_for_persist:
            yield f"event: progress\ndata: {json.dumps({'step': 0, 'total_steps': 8, 'label': '保存搜索结果', 'status': 'running'}, ensure_ascii=False)}\n\n"
            snapshot_id = await _persist_search_with_retry(keyword, search_type, all_items_for_persist)
            yield f"event: progress\ndata: {json.dumps({'step': 0, 'total_steps': 8, 'label': '保存搜索结果', 'status': 'done'}, ensure_ascii=False)}\n\n"
            if snapshot_id:
                hook_task_id = _create_task("post_search", 7)
                # Use RQ for background processing (scalable, persistent)
                try:
                    from app.core.task_queue import enqueue_task
                    from app.core.tasks import run_post_search_hooks_task
                    job_id = enqueue_task(
                        run_post_search_hooks_task,
                        keyword, all_items_for_persist, snapshot_id, hook_task_id,
                        priority='normal'
                    )
                    yield f"event: hooks_started\ndata: {json.dumps({'task_id': hook_task_id, 'job_id': job_id}, ensure_ascii=False)}\n\n"
                except Exception as rq_err:
                    logger.warning(f"RQ not available, falling back to asyncio: {rq_err}")
                    asyncio.create_task(
                        _run_post_search_hooks_bg(keyword, all_items_for_persist, snapshot_id, hook_task_id)
                    )
                    yield f"event: hooks_started\ndata: {json.dumps({'task_id': hook_task_id}, ensure_ascii=False)}\n\n"
        yield f"event: post_done\ndata: {json.dumps({'done': True}, ensure_ascii=False)}\n\n"

    _throttle_released = [False]

    async def _guarded_generator():
        try:
            async for chunk in event_generator():
                yield chunk
        finally:
            if not _throttle_released[0]:
                throttle.release(acquired, success=False)
            # 关闭Cookie数据库session
            if cookie_db_session:
                await cookie_db_session.close()

    return StreamingResponse(
        _guarded_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )


# ═══════════════════════════════════════════════════════════════════════════
# Captcha verification — headed browser for manual captcha solving
# ═══════════════════════════════════════════════════════════════════════════

@router.get("/captcha-verify/status")
async def captcha_verify_status():
    """Get current captcha verification session status (for polling)."""
    from app.services.playwright_search_service import get_captcha_session_status
    return get_captcha_session_status()


@router.post("/captcha-verify/reset")
async def captcha_verify_reset():
    """Force-reset captcha verification session if it gets stuck."""
    from app.services.playwright_search_service import reset_captcha_session
    return reset_captcha_session()


@router.post("/captcha-verify")
async def captcha_verify(
    keyword: str = Query("全屋定制", description="Search keyword to use for verification page"),
    cookie_id: int = Query(0, description="Cookie pool entry ID to update (0 = create new)"),
    phone: str = Query("", description="Phone number to auto-fill on login page"),
    label: str = Query("", description="Label for new pool entry (when cookie_id=0)"),
):
    """Launch a HEADED browser for Cookie acquisition only.

    Opens a visible browser for the user to complete captcha/login verification.
    After verification, cookies are saved and the browser is closed.
    The user can then retry search normally (headless XHR).
    """
    from app.services.playwright_search_service import launch_captcha_verification

    async def event_generator():
        async for status_data in launch_captcha_verification(
            keyword=keyword,
            phone=phone,
            cookie_id=cookie_id,
            label=label,
        ):
            yield f"event: status\ndata: {json.dumps(status_data, ensure_ascii=False, cls=_SafeEncoder)}\n\n"

        yield f"event: done\ndata: {json.dumps({'done': True}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/add-author")
async def add_author_from_search(
    body: AddAuthorRequest,
    db: AsyncSession = Depends(get_db),
):
    """Add an author from search results to monitoring."""
    from app.services.author_service import add_author

    # Check if already monitored
    existing = await db.execute(
        select(Author).where(Author.sec_uid == body.sec_uid)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="该博主已在监控列表中")

    try:
        author = await add_author(
            db,
            url=f"https://www.douyin.com/user/{body.sec_uid}",
            group_name=body.group_name or "default",
            hint_nickname=body.nickname or "",
            hint_avatar_url=body.avatar_url or "",
            hint_signature=body.signature or "",
            hint_follower_count=body.follower_count or 0,
            hint_unique_id=body.unique_id or "",
        )
        if not author:
            raise HTTPException(status_code=400, detail="添加失败，请检查 Cookie 是否有效")

        return {"success": True, "data": {"id": author.id, "nickname": author.nickname}}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Add author failed: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/add-video-author")
async def add_video_author(
    body: AddVideoRequest,
    db: AsyncSession = Depends(get_db),
):
    """Add the author of a video to monitoring (if not already monitored)."""
    from app.services.author_service import add_author

    # Check existing
    existing = await db.execute(
        select(Author).where(Author.sec_uid == body.sec_uid)
    )
    author_obj = existing.scalar_one_or_none()
    if author_obj:
        return {
            "success": True,
            "data": {"id": author_obj.id, "nickname": author_obj.nickname},
            "message": "该博主已在监控列表中",
        }

    try:
        author_obj = await add_author(
            db,
            url=f"https://www.douyin.com/user/{body.sec_uid}",
            group_name=body.group_name or "default",
            hint_nickname=body.nickname or "",
            hint_avatar_url=body.avatar_url or "",
            hint_follower_count=body.follower_count or 0,
        )
        if not author_obj:
            raise HTTPException(status_code=400, detail="添加失败，请检查 Cookie 是否有效")
        return {
            "success": True,
            "data": {"id": author_obj.id, "nickname": author_obj.nickname},
            "message": "博主已添加到监控列表，视频将在首次刷新后入库",
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Add video author failed: {e}")
        raise HTTPException(status_code=400, detail=str(e))


class RemoveAuthorRequest(BaseModel):
    sec_uid: str


@router.post("/remove-author")
async def remove_author_from_search(
    body: RemoveAuthorRequest,
    db: AsyncSession = Depends(get_db),
):
    """Remove an author from monitoring by sec_uid (from search results)."""
    existing = await db.execute(
        select(Author).where(Author.sec_uid == body.sec_uid)
    )
    author_obj = existing.scalar_one_or_none()
    if not author_obj:
        raise HTTPException(status_code=404, detail="该博主不在监控列表中")

    from app.services.author_service import delete_author
    success = await delete_author(db, author_obj.id)
    if not success:
        raise HTTPException(status_code=500, detail="取消监控失败")

    return {
        "success": True,
        "message": f"已取消对 {author_obj.nickname or '该博主'} 的监控",
    }


@router.get("/recommended-keywords")
async def recommended_keywords(db: AsyncSession = Depends(get_db)):
    """Suggest search keywords based on monitored authors' tags and video descriptions."""
    from app.models.video import Video
    import re

    # Collect tags from authors
    result = await db.execute(select(Author.tags).where(Author.tags != ""))
    tags = set()
    for row in result.scalars():
        if row:
            for tag in row.split(","):
                t = tag.strip()
                if t:
                    tags.add(t)

    # Collect common hashtags from top videos by engagement
    result = await db.execute(
        select(Video.desc)
        .where(Video.desc.isnot(None))
        .order_by(Video.digg_count.desc())
        .limit(50)
    )
    hashtags: dict[str, int] = {}
    for desc in result.scalars():
        if desc:
            for ht in re.findall(r"#(\S+)", desc):
                ht = ht.strip()
                if len(ht) >= 2:
                    hashtags[ht] = hashtags.get(ht, 0) + 1

    top_hashtags = sorted(hashtags.items(), key=lambda x: -x[1])[:20]

    return {
        "author_tags": sorted(tags),
        "trending_hashtags": [{"tag": t, "count": c} for t, c in top_hashtags],
    }


@router.get("/search-suggestions")
async def search_suggestions(
    keyword: str = Query(..., min_length=1, description="Keyword to get suggestions for"),
):
    """Get Douyin search suggestions (autocomplete + related keywords) for a keyword."""
    from app.core.crawler import fetch_search_suggestions

    import asyncio

    try:
        result = await fetch_search_suggestions(keyword)
        sug_list = result.get("sug_list", [])
        related_list = result.get("related_list", [])

        # Fire-and-forget SEO persist (don't block autocomplete response)
        async def _bg_seo_persist():
            try:
                from app.api.seo_library import persist_seo_keywords_from_search
                async with AsyncSessionLocal() as seo_db:
                    await persist_seo_keywords_from_search(
                        seo_db, search_keyword=keyword,
                        suggestions=sug_list, related_keywords=related_list,
                    )
                    await seo_db.commit()
            except Exception as seo_e:
                logger.warning(f"SEO auto-persist suggestions failed: {seo_e}")

        asyncio.create_task(_bg_seo_persist())

        return {
            "success": True,
            "keyword": keyword,
            "sug_list": sug_list,
            "related_list": related_list,
        }
    except Exception as e:
        logger.error(f"Search suggestions failed: {e}")
        return {
            "success": False,
            "keyword": keyword,
            "sug_list": [],
            "related_list": [],
        }


@router.get("/seo-keywords")
async def seo_keywords(
    keyword: Optional[str] = Query(None, description="Filter by search keyword"),
    db: AsyncSession = Depends(get_db),
):
    """Aggregate SEO keywords from historical search results.

    Returns high-frequency hashtags and video description keywords
    extracted from persisted search results, useful for short video SEO.
    """
    import re

    query = select(SearchResult.video_desc, SearchResult.author_nickname)
    if keyword:
        # Only look at snapshots matching this keyword
        query = (
            query.join(SearchSnapshot, SearchResult.snapshot_id == SearchSnapshot.id)
            .where(SearchSnapshot.keyword_text == keyword)
        )
    query = query.limit(500)

    result = await db.execute(query)
    rows = result.all()

    # Extract hashtags and keywords
    hashtag_counts: dict[str, int] = {}
    word_counts: dict[str, int] = {}

    for desc, _ in rows:
        if not desc:
            continue
        # Hashtags
        for ht in re.findall(r"#([^\s#]+)", desc):
            ht = ht.strip()
            if len(ht) >= 2:
                hashtag_counts[ht] = hashtag_counts.get(ht, 0) + 1
        # Chinese word segments (simple: 2-8 char sequences between punctuation)
        for seg in re.findall(r"[\u4e00-\u9fff]{2,8}", desc):
            word_counts[seg] = word_counts.get(seg, 0) + 1

    # Sort by frequency
    top_hashtags = sorted(hashtag_counts.items(), key=lambda x: -x[1])[:50]
    top_words = sorted(
        [(w, c) for w, c in word_counts.items() if c >= 2],
        key=lambda x: -x[1],
    )[:30]

    # Also get all unique keywords that have been searched
    kw_result = await db.execute(
        select(SearchSnapshot.keyword_text, func.count(SearchSnapshot.id).label("cnt"))
        .group_by(SearchSnapshot.keyword_text)
        .order_by(func.count(SearchSnapshot.id).desc())
        .limit(50)
    )
    searched_keywords = [
        {"keyword": row.keyword_text, "search_count": row.cnt}
        for row in kw_result.all()
    ]

    return {
        "hashtags": [{"tag": t, "count": c} for t, c in top_hashtags],
        "keywords": [{"word": w, "count": c} for w, c in top_words],
        "searched_keywords": searched_keywords,
    }


# ═══════════════════════════════════════════════════════════════════════════
# Keyword Management CRUD
# ═══════════════════════════════════════════════════════════════════════════

class KeywordRequest(BaseModel):
    keyword: str
    search_type: str = "video"
    is_active: bool = True
    schedule_minutes: int = 720  # default 12h, min 5 minutes
    search_publish_days: int = 0  # 0=不限,1,2,3,7,15,30,60,90,150


@router.get("/keywords")
async def list_keywords(db: AsyncSession = Depends(get_db)):
    """List all monitored search keywords."""
    from datetime import timedelta

    result = await db.execute(
        select(SearchKeyword).order_by(SearchKeyword.created_at.desc())
    )
    keywords = list(result.scalars().all())

    def _next_search_at(kw):
        if not kw.is_active:
            return None
        interval = getattr(kw, "schedule_minutes", None) or (getattr(kw, "schedule_hours", 12) or 12) * 60
        if kw.last_searched_at:
            return (kw.last_searched_at + timedelta(minutes=interval)).isoformat()
        return None  # never run → will run on next cycle

    return {
        "items": [
            {
                "id": kw.id,
                "keyword": kw.keyword,
                "search_type": kw.search_type,
                "is_active": kw.is_active,
                "schedule_minutes": getattr(kw, "schedule_minutes", None) or (getattr(kw, "schedule_hours", 12) or 12) * 60,
                "last_searched_at": kw.last_searched_at.isoformat() if kw.last_searched_at else None,
                "next_search_at": _next_search_at(kw),
                "last_search_success": getattr(kw, "last_search_success", None),
                "last_search_video_count": getattr(kw, "last_search_video_count", 0) or 0,
                "last_search_author_count": getattr(kw, "last_search_author_count", 0) or 0,
                "created_at": kw.created_at.isoformat() if kw.created_at else None,
                "keyword_source": getattr(kw, "keyword_source", "manual") or "manual",
                "keyword_category": getattr(kw, "keyword_category", "") or "",
                "discovered_author_count": getattr(kw, "discovered_author_count", 0) or 0,
                "high_match_author_count": getattr(kw, "high_match_author_count", 0) or 0,
                "effectiveness_score": round(getattr(kw, "effectiveness_score", 0) or 0, 2),
                "search_publish_days": getattr(kw, "search_publish_days", 0) or 0,
            }
            for kw in keywords
        ],
        "total": len(keywords),
    }


@router.post("/keywords")
async def add_keyword(body: KeywordRequest, db: AsyncSession = Depends(get_db)):
    """Add a new keyword to the monitoring list."""
    # Check duplicate
    existing = await db.execute(
        select(SearchKeyword).where(SearchKeyword.keyword == body.keyword)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="该关键词已存在")

    kw = SearchKeyword(
        keyword=body.keyword,
        search_type=body.search_type,
        is_active=body.is_active,
        schedule_minutes=max(5, body.schedule_minutes),
        search_publish_days=body.search_publish_days,
    )
    db.add(kw)
    await db.flush()
    return {"success": True, "data": {"id": kw.id, "keyword": kw.keyword}}


@router.put("/keywords/{keyword_id}")
async def update_keyword(
    keyword_id: int,
    body: KeywordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Update a monitored keyword's settings."""
    result = await db.execute(
        select(SearchKeyword).where(SearchKeyword.id == keyword_id)
    )
    kw = result.scalar_one_or_none()
    if not kw:
        raise HTTPException(status_code=404, detail="关键词不存在")

    kw.keyword = body.keyword
    kw.search_type = body.search_type
    kw.is_active = body.is_active
    kw.schedule_minutes = max(5, body.schedule_minutes)
    kw.search_publish_days = body.search_publish_days
    return {"success": True}


@router.delete("/keywords/{keyword_id}")
async def delete_keyword(keyword_id: int):
    """Delete a keyword and its search history (with DB lock retry)."""
    import asyncio

    max_retries = 3
    for attempt in range(max_retries):
        try:
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(SearchKeyword).where(SearchKeyword.id == keyword_id)
                )
                kw = result.scalar_one_or_none()
                if not kw:
                    raise HTTPException(status_code=404, detail="关键词不存在")

                snapshots = await db.execute(
                    select(SearchSnapshot.id).where(SearchSnapshot.keyword_id == keyword_id)
                )
                snap_ids = [s for s in snapshots.scalars()]
                if snap_ids:
                    await db.execute(
                        sql_delete(SearchResult).where(SearchResult.snapshot_id.in_(snap_ids))
                    )
                    await db.execute(
                        sql_delete(SearchSnapshot).where(SearchSnapshot.keyword_id == keyword_id)
                    )

                await db.execute(
                    sql_delete(SearchKeyword).where(SearchKeyword.id == keyword_id)
                )
                await db.commit()
            return {"success": True}
        except Exception as e:
            if "database is locked" in str(e) and attempt < max_retries - 1:
                logger.warning(f"[DeleteKeyword] DB locked, retry {attempt + 1}/{max_retries}")
                await asyncio.sleep(0.5 * (attempt + 1))
                continue
            if "database is locked" in str(e):
                raise HTTPException(status_code=503, detail="系统繁忙，请稍后重试")
            raise


# ═══════════════════════════════════════════════════════════════════════════
# Discovered Authors — helper + endpoints
# ═══════════════════════════════════════════════════════════════════════════

def _author_to_dict(a) -> dict:
    """Convert an Author ORM object to a JSON-serializable dict (complete fields)."""
    return {
        "id": a.id,
        "sec_uid": a.sec_uid,
        "nickname": a.nickname,
        "avatar_url": a.avatar_url,
        "signature": a.signature or "",
        "unique_id": a.unique_id or "",
        "follower_count": a.follower_count,
        "following_count": a.following_count,
        "aweme_count": a.aweme_count,
        "total_favorited": a.total_favorited,
        "tags": a.tags or "",
        "industry": a.industry or "",
        "group_name": a.group_name or "default",
        "is_monitoring": a.is_monitoring,
        "check_interval_minutes": a.check_interval_minutes,
        "last_check_at": a.last_check_at.isoformat() if a.last_check_at else None,
        "quality_score": a.quality_score,
        "quality_detail": a.quality_detail or "",
        "quality_updated_at": a.quality_updated_at.isoformat() if a.quality_updated_at else None,
        "first_seen_at": a.first_seen_at.isoformat() if a.first_seen_at else None,
        "last_seen_at": a.last_seen_at.isoformat() if a.last_seen_at else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
    }


@router.get("/discovered-authors")
async def list_discovered_authors(
    industry: Optional[str] = Query(None, description="Filter by industry"),
    monitoring_status: Optional[str] = Query(None, description="Filter: monitored/not_monitored/all"),
    sort_by: str = Query("last_seen_at", description="Sort field: follower_count/last_seen_at/created_at"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Get discovered authors from search results (simplified, using authors table)."""
    query = select(Author).where(Author.search_discovered == True)
    count_query = select(func.count(Author.id)).where(Author.search_discovered == True)

    if industry:
        query = query.where(Author.industry == industry)
        count_query = count_query.where(Author.industry == industry)

    if monitoring_status == "monitored":
        query = query.where(Author.is_monitoring == True)
        count_query = count_query.where(Author.is_monitoring == True)
    elif monitoring_status == "not_monitored":
        query = query.where(Author.is_monitoring == False)
        count_query = count_query.where(Author.is_monitoring == False)

    # Sorting
    sort_map = {
        "follower_count": Author.follower_count,
        "last_seen_at": Author.last_seen_at,
        "created_at": Author.created_at,
    }
    sort_col = sort_map.get(sort_by, Author.last_seen_at)
    query = query.order_by(sort_col.desc().nulls_last())

    total = (await db.execute(count_query)).scalar() or 0
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    authors = list(result.scalars().all())

    return {
        "items": [_author_to_dict(a) for a in authors],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/discovered-authors/{sec_uid}")
async def get_discovered_author_detail(
    sec_uid: str,
    db: AsyncSession = Depends(get_db),
):
    """Get detailed info for a discovered author, including search history."""
    result = await db.execute(
        select(Author).where(Author.sec_uid == sec_uid)
    )
    author = result.scalar_one_or_none()
    if not author:
        raise HTTPException(status_code=404, detail="未找到该作者")

    # Get all search results for this author
    results = await db.execute(
        select(SearchResult, SearchSnapshot.keyword_text, SearchSnapshot.searched_at)
        .join(SearchSnapshot, SearchResult.snapshot_id == SearchSnapshot.id)
        .where(SearchResult.author_sec_uid == sec_uid)
        .order_by(SearchSnapshot.searched_at.desc())
        .limit(100)
    )
    history = []
    for row in results.all():
        sr, kw_text, searched_at = row
        history.append({
            "keyword": kw_text,
            "position": sr.position,
            "video_desc": sr.video_desc,
            "digg_count": sr.digg_count,
            "comment_count": sr.comment_count,
            "searched_at": searched_at.isoformat() if searched_at else None,
        })

    return {
        "author": _author_to_dict(author),
        "search_history": history,
    }


@router.get("/keywords/{keyword_id}/history")
async def keyword_search_history(
    keyword_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get search history for a specific keyword."""
    result = await db.execute(
        select(SearchSnapshot)
        .where(SearchSnapshot.keyword_id == keyword_id)
        .order_by(SearchSnapshot.searched_at.desc())
        .limit(50)
    )
    snapshots = list(result.scalars().all())
    return {
        "items": [
            {
                "id": s.id,
                "total_results": s.total_results,
                "unique_authors": s.unique_authors,
                "new_authors": s.new_authors,
                "searched_at": s.searched_at.isoformat() if s.searched_at else None,
            }
            for s in snapshots
        ],
    }


@router.get("/keywords/{keyword_id}/trends")
async def keyword_author_trends(
    keyword_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get author trends for a keyword — shows how top authors evolve across snapshots."""
    # Get keyword
    kw_res = await db.execute(
        select(SearchKeyword).where(SearchKeyword.id == keyword_id)
    )
    kw = kw_res.scalar_one_or_none()
    if not kw:
        raise HTTPException(status_code=404, detail="关键词不存在")

    # Get recent snapshots for this keyword
    snap_res = await db.execute(
        select(SearchSnapshot)
        .where(SearchSnapshot.keyword_id == keyword_id)
        .order_by(SearchSnapshot.searched_at.desc())
        .limit(10)
    )
    snapshots = list(snap_res.scalars().all())
    if not snapshots:
        return {"keyword": kw.keyword, "snapshots": [], "authors": []}

    snap_ids = [s.id for s in snapshots]

    # Get all results from these snapshots
    all_res = await db.execute(
        select(SearchResult)
        .where(SearchResult.snapshot_id.in_(snap_ids))
    )
    all_results = list(all_res.scalars().all())

    # Build author appearance data: { sec_uid: { snap_id: [positions...] } }
    author_data: dict = {}
    author_info: dict = {}
    for r in all_results:
        if not r.author_sec_uid:
            continue
        if r.author_sec_uid not in author_data:
            author_data[r.author_sec_uid] = {}
            author_info[r.author_sec_uid] = {
                "nickname": r.author_nickname,
                "avatar_url": r.author_avatar_url,
                "follower_count": r.author_follower_count,
            }
        snap_map = author_data[r.author_sec_uid]
        snap_map.setdefault(r.snapshot_id, []).append(r.position)

    # Top authors by total appearances
    top_authors = sorted(
        author_data.keys(),
        key=lambda uid: sum(len(positions) for positions in author_data[uid].values()),
        reverse=True,
    )[:20]

    timeline = [
        {"snapshot_id": s.id, "searched_at": s.searched_at.isoformat() if s.searched_at else None}
        for s in reversed(snapshots)
    ]

    authors_trend = []
    for uid in top_authors:
        trend_points = []
        for snap in reversed(snapshots):
            positions = author_data[uid].get(snap.id, [])
            trend_points.append({
                "snapshot_id": snap.id,
                "count": len(positions),
                "avg_position": round(sum(positions) / len(positions), 1) if positions else None,
            })
        info = author_info[uid]
        authors_trend.append({
            "sec_uid": uid,
            "nickname": info["nickname"],
            "avatar_url": info["avatar_url"],
            "follower_count": info["follower_count"],
            "trend": trend_points,
        })

    return {
        "keyword": kw.keyword,
        "timeline": timeline,
        "authors": authors_trend,
    }


# ═══════════════════════════════════════════════════════════════════════════
# LLM Keyword Generation
# ═══════════════════════════════════════════════════════════════════════════

class GenerateKeywordsRequest(BaseModel):
    auto_add: bool = False
    max_keywords: int = 20


@router.post("/generate-keywords")
async def generate_keywords(
    body: GenerateKeywordsRequest,
    db: AsyncSession = Depends(get_db),
):
    """Generate search keywords using LLM based on demand and company profiles.

    POST /api/discovery/generate-keywords
    Body: { auto_add: bool, max_keywords: int }
    """
    from app.services.keyword_gen_service import generate_keywords as gen_kw
    result = await gen_kw(db, max_keywords=body.max_keywords, auto_add=body.auto_add)
    if body.auto_add and result.get("added_ids"):
        await db.commit()
    return result


# ═══════════════════════════════════════════════════════════════════════════
# Background Task Progress API
# ═══════════════════════════════════════════════════════════════════════════

@router.get("/task-progress/{task_id}")
async def get_task_progress(task_id: str):
    """Query progress of a background AI batch task."""
    info = _task_progress.get(task_id)
    if not info:
        return JSONResponse(status_code=404, content={"error": "任务不存在或已过期"})
    elapsed = time.time() - info["started_at"]
    pct = round(info["done"] / info["total"] * 100, 1) if info["total"] > 0 else 0
    return {
        **info,
        "percent": pct,
        "elapsed_seconds": round(elapsed, 1),
    }


@router.get("/task-progress")
async def list_task_progress():
    """List all recent/active background tasks."""
    items = []
    for tid, info in _task_progress.items():
        elapsed = time.time() - info["started_at"]
        pct = round(info["done"] / info["total"] * 100, 1) if info["total"] > 0 else 0
        items.append({**info, "percent": pct, "elapsed_seconds": round(elapsed, 1)})
    items.sort(key=lambda x: x["started_at"], reverse=True)
    return {"tasks": items}


@router.get("/batch-counts")
async def get_batch_counts(db: AsyncSession = Depends(get_db)):
    """Get counts of discovered authors (simplified)."""

    total = (await db.execute(
        select(func.count(Author.id)).where(Author.search_discovered == True)
    )).scalar() or 0

    monitored = (await db.execute(
        select(func.count(Author.id)).where(
            Author.search_discovered == True,
            Author.is_monitoring == True
        )
    )).scalar() or 0

    return {
        "total_authors": total,
        "monitored": monitored,
        "not_monitored": total - monitored,
    }


@router.delete("/clear-all-authors")
async def clear_all_discovered_authors():
    """Delete ALL discovered authors and their search results. Full module reset.

    Cancels running background tasks and retries on database lock.
    """
    import asyncio as _aio

    # Mark all running tasks as cancelled so background loops stop
    for tid, info in _task_progress.items():
        if info.get("status") == "running":
            info["status"] = "cancelled"
            info["message"] = "已取消 — 用户清空了博主库"

    # Retry DELETE with back-off in case DB is still locked
    MAX_RETRIES = 5
    for attempt in range(MAX_RETRIES):
        try:
            async with AsyncSessionLocal() as fresh_db:
                fresh_db.autoflush = False
                # Delete only search-discovered authors that are not being monitored
                deleted_authors = (await fresh_db.execute(
                    sql_delete(Author).where(
                        Author.search_discovered == True,
                        Author.is_monitoring == False
                    )
                )).rowcount
                deleted_results = (await fresh_db.execute(sql_delete(SearchResult))).rowcount
                deleted_snapshots = (await fresh_db.execute(sql_delete(SearchSnapshot))).rowcount
                await fresh_db.commit()
            return {
                "success": True,
                "ok": True,
                "deleted_authors": deleted_authors,
                "deleted_results": deleted_results,
                "deleted_snapshots": deleted_snapshots,
                "message": f"已清除 {deleted_authors} 个博主、{deleted_results} 条搜索结果、{deleted_snapshots} 条快照"
            }
        except Exception as e:
            if "database is locked" in str(e) and attempt < MAX_RETRIES - 1:
                logger.warning(f"[ClearAuthors] DB locked, retry {attempt + 1}/{MAX_RETRIES}")
                await _aio.sleep(2 * (attempt + 1))
            else:
                logger.error(f"[ClearAuthors] Failed: {e}")
                return JSONResponse(status_code=500, content={
                    "success": False,
                    "ok": False,
                    "message": f"清除失败: {str(e)[:100]}"
                })


# ═══════════════════════════════════════════════════════════════════════════
# AI Batch Filter Authors (Two-Level Filtering)
# ═══════════════════════════════════════════════════════════════════════════

class BatchClassifyRequest(BaseModel):
    sec_uids: List[str] = []  # empty = classify all unclassified
    force: bool = False


@router.post("/classify-authors")
async def batch_classify_authors_endpoint(
    body: BatchClassifyRequest,
    db: AsyncSession = Depends(get_db),
):
    """Manual evaluation for hand-picked authors.

    Requires sec_uids — the user selects which authors to evaluate from the
    "not auto-selected" pool.  Runs the same pipeline as the automatic funnel
    (fetch window works → Top% works → data extraction → LLM evaluation).

    POST /api/discovery/classify-authors
    Body: { sec_uids: ["uid1", "uid2", ...], force: false }
    """
    import asyncio
    from app.services.demand_profile_service import get_active_profile
    from app.services.cookie_pool_service import get_best_cookie_for_monitor

    if not body.sec_uids:
        return {"success": False, "message": "请选择要评价的作者", "classified": 0}

    sec_uids = body.sec_uids
    total = len(sec_uids)
    task_id = _create_task("manual_eval", total)

    profile = await get_active_profile(db)
    cookie = await get_best_cookie_for_monitor(db)

    async def _bg_manual_eval():
        from app.services.author_funnel_service import run_manual_evaluation
        done = 0
        failed = 0

        async def _progress_cb(step_name, label, **kw):
            nonlocal done
            current = kw.get("current", done)
            _update_task(task_id, done=current)

        try:
            async with AsyncSessionLocal() as bg_db:
                bg_profile = await get_active_profile(bg_db)

                result = await run_manual_evaluation(
                    bg_db, sec_uids, bg_profile,
                    cookie_str=cookie,
                    progress_callback=_progress_cb,
                )
                await bg_db.commit()
                done = result.get("authors_evaluated", 0)
                works = result.get("works_evaluated", 0)
        except Exception as e:
            logger.error(f"[ManualEvalBG] Pipeline error: {str(e)[:120]}")
            failed = total - done

        _update_task(
            task_id, done=done, failed=failed, status="completed",
            message=f"已完成 {done}/{total} 位作者手动评价"
                    + (f"，{failed} 失败" if failed else ""),
        )

    asyncio.create_task(_bg_manual_eval())
    return {
        "success": True,
        "message": f"已启动手动评价任务，共 {total} 位作者",
        "classified": total,
        "background": True,
        "task_id": task_id,
    }


@router.post("/score-by-type")
async def batch_score_by_type_endpoint(
    body: BatchClassifyRequest,
    db: AsyncSession = Depends(get_db),
):
    """Trigger type-specific scoring for discovered authors (simplified).

    Runs as a background task to avoid HTTP timeout. Returns immediately.
    POST /api/discovery/score-by-type
    """
    import asyncio
    from app.services.demand_profile_service import get_active_profile

    profile_id = None
    profile = await get_active_profile(db)
    if not profile:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "没有激活的需求画像"},
        )
    profile_id = profile.id

    if not body.sec_uids:
        q = select(Author.sec_uid).where(Author.search_discovered == True)
        res = await db.execute(q)
        sec_uids = [row[0] for row in res.all()]
    else:
        sec_uids = body.sec_uids

    if not sec_uids:
        return {"success": True, "message": "没有可评分的作者", "scored": 0}

    total = len(sec_uids)
    task_id = _create_task("score", total)

    async def _bg_score():
        from app.services.type_specific_scoring_service import batch_score_by_type
        from app.services.demand_profile_service import get_profile
        BATCH_SIZE = 20
        MAX_RETRIES = 3
        done = 0
        failed = 0
        for i in range(0, len(sec_uids), BATCH_SIZE):
            if _task_progress.get(task_id, {}).get("status") == "cancelled":
                logger.info(f"[ScoreBG] Cancelled at {done}/{total}")
                return
            batch_uids = sec_uids[i:i + BATCH_SIZE]
            ok = False
            for attempt in range(MAX_RETRIES):
                async with AsyncSessionLocal() as bg_db:
                    try:
                        bg_db.autoflush = False
                        bg_profile = await get_profile(bg_db, profile_id)
                        if not bg_profile:
                            logger.error("[ScoreBG] Profile not found")
                            _update_task(task_id, status="failed", message="需求画像不存在")
                            return
                        res = await bg_db.execute(
                            select(DA).where(DA.sec_uid.in_(batch_uids))
                        )
                        authors = list(res.scalars().all())
                        await batch_score_by_type(bg_db, authors, bg_profile)
                        await bg_db.commit()
                        done += len(authors)
                        _update_task(task_id, done=done)
                        logger.info(f"[ScoreBG] Progress: {done}/{total}")
                        ok = True
                        break
                    except Exception as e:
                        try:
                            await bg_db.rollback()
                        except Exception:
                            pass
                        if attempt < MAX_RETRIES - 1:
                            logger.warning(f"[ScoreBG] Batch retry {attempt + 1}: {str(e)[:80]}")
                            await asyncio.sleep(3 * (attempt + 1))
                        else:
                            logger.error(f"[ScoreBG] Batch failed after {MAX_RETRIES} retries: {str(e)[:80]}")
            if not ok:
                failed += len(batch_uids)
                _update_task(task_id, failed=failed)
            await asyncio.sleep(0.5)
        _update_task(task_id, done=done, failed=failed, status="completed",
                     message=f"已完成 {done}/{total} 位作者评分" + (f"，{failed} 失败" if failed else ""))
        logger.info(f"[ScoreBG] Completed: {done}/{total} authors scored, {failed} failed")

    asyncio.create_task(_bg_score())
    return {
        "success": True,
        "message": f"已启动后台评分任务，共 {total} 位作者，分批处理中",
        "scored": total,
        "background": True,
        "task_id": task_id,
    }


@router.get("/author-trend/{sec_uid}")
async def get_author_trend(
    sec_uid: str,
    window_days: int = Query(90, ge=7, le=365),
    db: AsyncSession = Depends(get_db),
):
    """Get trend analysis data for a monitored author.

    GET /api/discovery/author-trend/{sec_uid}?window_days=90
    """
    from app.services.trend_analysis_service import analyze_author_trend
    result = await analyze_author_trend(db, sec_uid, window_days)
    return result


@router.post("/competitor-discover")
async def discover_from_competitors(
    body: dict,
    db: AsyncSession = Depends(get_db),
):
    """Discover similar authors from competitor profiles.

    POST /api/discovery/competitor-discover
    Body: { sec_uids: ["uid1", "uid2"] }
    """
    from app.services.competitor_discovery_service import discover_from_multiple_competitors
    from app.services.cookie_pool_service import get_best_cookie_for_search

    sec_uids = body.get("sec_uids", [])
    if not sec_uids:
        return {"success": False, "message": "No competitor sec_uids provided"}

    cookie_str = await get_best_cookie_for_search(db) or ""
    result = await discover_from_multiple_competitors(db, sec_uids, cookie_str)
    await db.commit()
    return {"success": True, **result}


@router.post("/similar-author-discover")
async def discover_similar_authors_endpoint(
    body: dict,
    db: AsyncSession = Depends(get_db),
):
    """Discover similar authors via Douyin's recommendation.

    POST /api/discovery/similar-author-discover
    Body: { sec_uid: "target_uid" }
    """
    from app.services.similar_author_service import discover_similar_authors
    from app.services.cookie_pool_service import get_best_cookie_for_search

    sec_uid = body.get("sec_uid", "")
    if not sec_uid:
        return {"success": False, "message": "sec_uid is required"}

    cookie_str = await get_best_cookie_for_search(db) or ""
    discovered = await discover_similar_authors(db, sec_uid, cookie_str=cookie_str)
    await db.commit()
    return {
        "success": True,
        "total_discovered": len(discovered),
        "discovered": discovered,
    }


@router.post("/hashtag-discover")
async def discover_from_hashtags_endpoint(
    body: dict,
    db: AsyncSession = Depends(get_db),
):
    """Discover authors from hashtag/topic search.

    POST /api/discovery/hashtag-discover
    Body: { hashtags: ["tag1", "tag2"] }
    """
    from app.services.hashtag_discovery_service import discover_from_multiple_hashtags
    from app.services.cookie_pool_service import get_best_cookie_for_search

    hashtags = body.get("hashtags", [])
    if not hashtags:
        return {"success": False, "message": "hashtags list is required"}

    cookie_str = await get_best_cookie_for_search(db) or ""
    result = await discover_from_multiple_hashtags(db, hashtags, cookie_str)
    await db.commit()
    return {"success": True, **result}


class BatchFilterRequest(BaseModel):
    sec_uids: List[str] = []  # empty = filter all unfiltered
    force: bool = False


@router.post("/batch-filter-authors")
async def batch_filter_authors_endpoint(
    body: BatchFilterRequest,
    db: AsyncSession = Depends(get_db),
):
    """Trigger batch quality evaluation (redirects to classify-authors endpoint).

    This endpoint now delegates to the unified quality evaluation system.
    Kept for backward compatibility with existing frontend calls.
    """
    classify_body = BatchClassifyRequest(sec_uids=body.sec_uids, force=body.force)
    return await batch_classify_authors_endpoint(classify_body, db)
