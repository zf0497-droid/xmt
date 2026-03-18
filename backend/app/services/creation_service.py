"""文案创作服务 — 原创/二创编排，SSE流式输出。"""

import json
import logging
import time
from typing import AsyncGenerator, Optional

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.creation_task import CreationTask
from app.services.llm_streaming_service import stream_chat_completion
from app.services.prompt_module_service import assemble_prompt

logger = logging.getLogger(__name__)


def _sse_event(event: str, data: dict) -> str:
    """格式化SSE事件。"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def generate_stream(
    db: AsyncSession,
    module_ids: list[int],
    model_slot: str = "default",
    version_count: int = 1,
    topic: str = "",
    custom_instruction: str = "",
) -> AsyncGenerator[str, None]:
    """原创文案流式生成。

    逐版本生成，每个版本流式输出token，生成完毕后保存到数据库。
    """
    start_time = time.time()

    # 拼装prompt
    system_prompt, user_prompt, snapshot_json = await assemble_prompt(
        db, module_ids, topic=topic, custom_instruction=custom_instruction
    )

    # 创建任务记录
    task = CreationTask(
        task_type="original",
        status="generating",
        model_slot=model_slot,
        module_ids=json.dumps(module_ids),
        prompt_snapshot=snapshot_json,
        topic=topic,
        custom_instruction=custom_instruction,
        version_count=version_count,
    )
    db.add(task)
    await db.flush()
    await db.refresh(task)
    task_id = task.id

    versions = []
    total_tokens = 0

    try:
        for v in range(1, version_count + 1):
            # 通知当前版本开始
            yield _sse_event("status", {
                "step": "generating",
                "version": v,
                "total": version_count,
            })

            # 多版本时user_prompt加版本提示
            ver_prompt = user_prompt
            if version_count > 1:
                ver_prompt += f"\n\n（这是第{v}个版本，请提供与其他版本不同角度/风格的创作）"

            # 流式生成
            full_text = ""
            token_count = 0
            async for chunk in stream_chat_completion(system_prompt, ver_prompt, slot=model_slot):
                full_text += chunk
                token_count += 1  # 粗略计数，每个chunk约1 token
                yield _sse_event("token", {"text": chunk, "version": v})

            versions.append(full_text)
            total_tokens += token_count

            yield _sse_event("version_done", {
                "version": v,
                "text": full_text,
                "tokens": token_count,
            })

        # 更新任务记录
        duration_ms = int((time.time() - start_time) * 1000)
        task.status = "completed"
        task.result_versions = json.dumps(versions, ensure_ascii=False)
        task.total_tokens = total_tokens
        task.duration_ms = duration_ms
        await db.flush()

        yield _sse_event("done", {
            "task_id": task_id,
            "total_tokens": total_tokens,
            "duration_ms": duration_ms,
        })

    except Exception as e:
        logger.error(f"创作任务 {task_id} 失败: {e}")
        task.status = "failed"
        task.error_message = str(e)[:2000]
        await db.flush()
        yield _sse_event("error", {"message": str(e)[:500]})


async def recreate_stream(
    db: AsyncSession,
    module_ids: list[int],
    model_slot: str = "default",
    version_count: int = 1,
    source_text: str = "",
    source_url: str = "",
    source_platform: str = "",
    custom_instruction: str = "",
) -> AsyncGenerator[str, None]:
    """二创文案流式生成。"""
    start_time = time.time()

    # 拼装prompt（传入source_text）
    system_prompt, user_prompt, snapshot_json = await assemble_prompt(
        db, module_ids,
        source_text=source_text,
        custom_instruction=custom_instruction,
    )

    # 创建任务记录
    task = CreationTask(
        task_type="recreate",
        status="generating",
        model_slot=model_slot,
        module_ids=json.dumps(module_ids),
        prompt_snapshot=snapshot_json,
        custom_instruction=custom_instruction,
        version_count=version_count,
        source_text=source_text,
        source_url=source_url,
        source_platform=source_platform,
    )
    db.add(task)
    await db.flush()
    await db.refresh(task)
    task_id = task.id

    versions = []
    total_tokens = 0

    try:
        for v in range(1, version_count + 1):
            yield _sse_event("status", {
                "step": "generating",
                "version": v,
                "total": version_count,
            })

            ver_prompt = user_prompt
            if version_count > 1:
                ver_prompt += f"\n\n（这是第{v}个改写版本，请提供与其他版本不同角度/风格的改写）"

            full_text = ""
            token_count = 0
            async for chunk in stream_chat_completion(system_prompt, ver_prompt, slot=model_slot):
                full_text += chunk
                token_count += 1
                yield _sse_event("token", {"text": chunk, "version": v})

            versions.append(full_text)
            total_tokens += token_count

            yield _sse_event("version_done", {
                "version": v,
                "text": full_text,
                "tokens": token_count,
            })

        duration_ms = int((time.time() - start_time) * 1000)
        task.status = "completed"
        task.result_versions = json.dumps(versions, ensure_ascii=False)
        task.total_tokens = total_tokens
        task.duration_ms = duration_ms
        await db.flush()

        yield _sse_event("done", {
            "task_id": task_id,
            "total_tokens": total_tokens,
            "duration_ms": duration_ms,
        })

    except Exception as e:
        logger.error(f"二创任务 {task_id} 失败: {e}")
        task.status = "failed"
        task.error_message = str(e)[:2000]
        await db.flush()
        yield _sse_event("error", {"message": str(e)[:500]})


# ══════════════════════════════════════════════════════
# 任务查询
# ══════════════════════════════════════════════════════

async def get_tasks(
    db: AsyncSession,
    task_type: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
):
    """获取创作任务列表。"""
    q = select(CreationTask).order_by(desc(CreationTask.id))
    if task_type:
        q = q.where(CreationTask.task_type == task_type)
    q = q.offset(offset).limit(limit)
    result = await db.execute(q)
    return result.scalars().all()


async def get_task(db: AsyncSession, task_id: int):
    """获取单个任务。"""
    result = await db.execute(select(CreationTask).where(CreationTask.id == task_id))
    return result.scalar_one_or_none()


async def delete_task(db: AsyncSession, task_id: int) -> bool:
    """删除任务。"""
    task = await get_task(db, task_id)
    if not task:
        return False
    await db.delete(task)
    await db.flush()
    return True
