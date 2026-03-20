"""文案创作服务 — 提示词驱动的统一生成，SSE流式输出。"""

import json
import logging
import time
from typing import AsyncGenerator, Optional

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.creation_task import CreationTask
from app.services.template_service import assemble_prompt
from app.services.llm_streaming_service import stream_chat_messages as stream_messages

logger = logging.getLogger(__name__)


def _sse_event(event: str, data: dict) -> str:
    """格式化SSE事件。"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


# ══════════════════════════════════════════════════════
# 统一生成（唯一路径）
# ══════════════════════════════════════════════════════

async def generate_stream(
    db: AsyncSession,
    template_id: int,
    model_slot: str = "default",
    version_count: int = 1,
    word_count: int = 0,
    topic: str = "",
    source_text: str = "",
    source_url: str = "",
    custom_instruction: str = "",
) -> AsyncGenerator[str, None]:
    """提示词驱动的统一文案生成（SSE流式）。"""
    start_time = time.time()

    system_prompt, user_prompt = await assemble_prompt(
        db, template_id,
        topic=topic,
        source_text=source_text,
        custom_instruction=custom_instruction,
        word_count=word_count,
    )

    task = CreationTask(
        task_type="template",
        status="generating",
        model_slot=model_slot,
        template_id=template_id,
        word_count=word_count,
        prompt_snapshot=json.dumps({
            "template_id": template_id,
            "system_prompt": system_prompt[:500],
            "user_prompt": user_prompt[:500],
        }, ensure_ascii=False),
        topic=topic,
        custom_instruction=custom_instruction,
        version_count=version_count,
        source_text=source_text,
        source_url=source_url,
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
                ver_prompt += f"\n\n（这是第{v}个版本，请提供与其他版本不同角度/风格的创作）"

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": ver_prompt},
            ]

            full_text = ""
            token_count = 0
            async for chunk in stream_messages(messages, slot=model_slot):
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
        logger.error(f"生成任务 {task_id} 失败: {e}")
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
    result = await db.execute(select(CreationTask).where(CreationTask.id == task_id))
    return result.scalar_one_or_none()


async def delete_task(db: AsyncSession, task_id: int) -> bool:
    task = await get_task(db, task_id)
    if not task:
        return False
    await db.delete(task)
    await db.flush()
    return True
