"""对话服务 — 会话管理 + 流式对话 + 生成整合。"""

import asyncio
import json
import logging
import time
import uuid
from typing import Optional, AsyncGenerator

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import ChatSession, ChatMessage
from app.services.company_profile_service import get_fields, profile_to_prompt_text
from app.services.template_service import get_template_modules, assemble_prompt
from app.services.llm_streaming_service import stream_chat_messages, resolve_model_config

logger = logging.getLogger(__name__)


def _sse_event(event: str, data: dict) -> str:
    """格式化SSE事件。"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


# ══════════════════════════════════════════════════════
# 会话 CRUD
# ══════════════════════════════════════════════════════

async def create_session(
    db: AsyncSession,
    template_id: Optional[int] = None,
    task_id: Optional[int] = None,
    title: Optional[str] = None,
    model_slot: str = "default",
    context_turns: int = 4,
) -> ChatSession:
    """创建对话会话。"""
    session = ChatSession(
        template_id=template_id,
        task_id=task_id,
        title=title or "新对话",
        status="active",
        model_slot=model_slot,
        context_turns=context_turns,
    )
    db.add(session)
    await db.flush()
    await db.refresh(session)
    return session


async def get_sessions(db: AsyncSession, limit: int = 50):
    """获取会话列表，按创建时间倒序。"""
    q = select(ChatSession).order_by(desc(ChatSession.id)).limit(limit)
    result = await db.execute(q)
    return result.scalars().all()


async def get_session(db: AsyncSession, session_id: int) -> Optional[ChatSession]:
    result = await db.execute(select(ChatSession).where(ChatSession.id == session_id))
    return result.scalar_one_or_none()


async def get_session_with_messages(db: AsyncSession, session_id: int) -> Optional[dict]:
    session = await get_session(db, session_id)
    if not session:
        return None
    messages = await _get_messages(db, session_id)
    return {"session": session, "messages": messages}


async def update_session(db: AsyncSession, session_id: int, data: dict) -> Optional[ChatSession]:
    """更新会话属性。"""
    session = await get_session(db, session_id)
    if not session:
        return None
    for k, v in data.items():
        if hasattr(session, k):
            setattr(session, k, v)
    await db.flush()
    await db.refresh(session)
    return session


async def delete_session(db: AsyncSession, session_id: int) -> bool:
    session = await get_session(db, session_id)
    if not session:
        return False
    await db.delete(session)
    await db.flush()
    return True


async def edit_message(db: AsyncSession, session_id: int, message_id: int, content: str) -> bool:
    """编辑消息内容。"""
    result = await db.execute(
        select(ChatMessage).where(
            ChatMessage.id == message_id,
            ChatMessage.session_id == session_id,
        )
    )
    msg = result.scalar_one_or_none()
    if not msg:
        return False
    msg.content = content
    await db.flush()
    return True


async def delete_message(db: AsyncSession, session_id: int, message_id: int) -> bool:
    """删除单条消息。"""
    result = await db.execute(
        select(ChatMessage).where(
            ChatMessage.id == message_id,
            ChatMessage.session_id == session_id,
        )
    )
    msg = result.scalar_one_or_none()
    if not msg:
        return False
    await db.delete(msg)
    await db.flush()
    return True


async def message_to_library(
    db: AsyncSession, session_id: int, message_id: int,
    category_id: int, title: Optional[str] = None,
) -> Optional[dict]:
    """将消息内容加入文案库。"""
    result = await db.execute(
        select(ChatMessage).where(
            ChatMessage.id == message_id,
            ChatMessage.session_id == session_id,
        )
    )
    msg = result.scalar_one_or_none()
    if not msg:
        return None

    from app.services.content_library_service import create_content
    item = await create_content(db, {
        "title": title or "",
        "content": msg.content,
        "category_id": category_id,
    })
    return {"ok": True, "content_id": item.id}


async def save_source_text_message(
    db: AsyncSession, session_id: int, content: str, meta: dict,
) -> Optional[ChatMessage]:
    """保存提取文案为source_text类型的用户消息。"""
    session = await get_session(db, session_id)
    if not session:
        return None
    msg = ChatMessage(
        session_id=session_id,
        role="user",
        content=content,
        msg_metadata=json.dumps(meta, ensure_ascii=False),
    )
    db.add(msg)
    await db.flush()
    await db.refresh(msg)
    await _auto_title(db, session, f"[提取] {content[:15]}")
    await db.commit()
    return msg


async def _get_messages(db: AsyncSession, session_id: int):
    q = select(ChatMessage).where(
        ChatMessage.session_id == session_id
    ).order_by(ChatMessage.id)
    result = await db.execute(q)
    return result.scalars().all()


# ══════════════════════════════════════════════════════
# 流式对话 + 生成
# ══════════════════════════════════════════════════════

async def send_message_stream(
    db: AsyncSession,
    session_id: int,
    content: str,
    slot: str = "default",
    attachments: list[dict] | None = None,
    generate_params: dict | None = None,
) -> AsyncGenerator[str, None]:
    """发送消息并流式返回AI回复。

    如果 generate_params 存在，走生成路径（提示词驱动多版本）；
    否则走普通对话路径。
    """
    session = await get_session(db, session_id)
    if not session:
        yield _sse_event("error", {"message": "会话不存在"})
        return

    if generate_params:
        async for event in _generate_in_chat(db, session, content, slot, generate_params):
            yield event
    else:
        async for event in _chat_stream(db, session, content, slot, attachments):
            yield event


async def _chat_stream(
    db: AsyncSession,
    session: ChatSession,
    content: str,
    slot: str,
    attachments: list[dict] | None,
) -> AsyncGenerator[str, None]:
    """普通对话流式生成。"""
    model_config = resolve_model_config(slot)
    model_name = model_config.get("name") or model_config.get("model") or slot

    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=content,
        attachments=json.dumps(attachments, ensure_ascii=False) if attachments else "[]",
        msg_metadata=json.dumps({"type": "chat"}, ensure_ascii=False),
    )
    db.add(user_msg)
    await db.flush()
    await db.refresh(user_msg)
    await _auto_title(db, session, content)
    await db.commit()

    yield _sse_event("user_message", {"id": user_msg.id, "content": content})

    messages = await _build_messages(db, session)

    full_text = ""
    token_count = 0

    try:
        yield _sse_event("status", {"step": "generating"})

        async for chunk in stream_chat_messages(messages, slot=slot):
            full_text += chunk
            token_count += 1
            yield _sse_event("token", {"text": chunk})

        debug_context = {
            "session_id": session.id,
            "template_id": session.template_id,
            "context_turns": session.context_turns,
            "slot": slot,
            "model_config": {k: v for k, v in model_config.items() if k != "api_key"},
        }
        ai_meta = {
            "type": "chat",
            "token_count": token_count,
            "model_name": model_name,
            "debug_context": debug_context,
            "debug_request": messages,
            "debug_response": {"content": full_text, "token_count": token_count, "model_name": model_name},
        }
        ai_msg = ChatMessage(
            session_id=session.id,
            role="assistant",
            content=full_text,
            token_count=token_count,
            msg_metadata=json.dumps(ai_meta, ensure_ascii=False),
        )
        db.add(ai_msg)
        await db.flush()
        await db.refresh(ai_msg)
        await db.commit()

        yield _sse_event("done", {
            "message_id": ai_msg.id,
            "content": full_text,
            "token_count": token_count,
            "model_name": model_name,
            "debug_context": debug_context,
            "debug_request": messages,
            "debug_response": {"content": full_text, "token_count": token_count, "model_name": model_name},
        })

    except Exception as e:
        logger.error(f"对话生成失败 session={session.id}: {e}")
        yield _sse_event("error", {"message": str(e)[:500]})


async def _generate_in_chat(
    db: AsyncSession,
    session: ChatSession,
    content: str,
    slot: str,
    params: dict,
) -> AsyncGenerator[str, None]:
    """在对话中走生成路径：保存用户消息，多版本流式生成。"""
    template_id = params.get("template_id") or session.template_id
    version_count = min(max(params.get("version_count", 1), 1), 5)
    word_count = params.get("word_count", 0)
    topic = params.get("topic", "") or content
    source_text = params.get("source_text", "")
    source_url = params.get("source_url", "")
    custom_instruction = params.get("custom_instruction", "")
    group_id = str(uuid.uuid4())

    model_config = resolve_model_config(slot)
    model_name = model_config.get("name") or model_config.get("model") or slot

    # 保存用户消息
    user_meta = {
        "type": "generate",
        "generate_group_id": group_id,
        "template_id": template_id,
        "version_count": version_count,
        "word_count": word_count,
    }
    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=content or topic,
        msg_metadata=json.dumps(user_meta, ensure_ascii=False),
    )
    db.add(user_msg)
    await db.flush()
    await db.refresh(user_msg)
    await _auto_title(db, session, content or topic)
    await db.commit()

    yield _sse_event("user_message", {"id": user_msg.id, "content": user_msg.content})

    # 拼装prompt
    if template_id:
        system_prompt, user_prompt = await assemble_prompt(
            db, template_id,
            topic=topic,
            source_text=source_text,
            custom_instruction=custom_instruction,
            word_count=word_count,
        )
    else:
        system_prompt = "你是一位资深新媒体文案专家。"
        parts = []
        if topic:
            parts.append(f"## 创作主题\n{topic}")
        if source_text:
            parts.append(f"## 原文内容\n{source_text}")
        if custom_instruction:
            parts.append(f"## 额外要求\n{custom_instruction}")
        if word_count > 0:
            parts.append(f"## 字数要求\n请将文案控制在{word_count}字左右。")
        user_prompt = "\n\n".join(parts) if parts else "请根据以上设定生成文案。"

    start_time = time.time()
    total_tokens = 0

    try:
        for v_idx in range(version_count):
            yield _sse_event("version_start", {
                "version_index": v_idx,
                "version_total": version_count,
                "generate_group_id": group_id,
            })

            ver_prompt = user_prompt
            if version_count > 1:
                ver_prompt += f"\n\n（这是第{v_idx + 1}/{version_count}个版本，请只输出1个完整文案，用与其他版本不同的角度/风格创作）"

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": ver_prompt},
            ]

            full_text = ""
            token_count = 0
            async for chunk in stream_chat_messages(messages, slot=slot):
                full_text += chunk
                token_count += 1
                yield _sse_event("token", {"text": chunk, "version_index": v_idx})

            total_tokens += token_count
            duration_ms = int((time.time() - start_time) * 1000)
            word_cnt = len(full_text.replace(" ", "").replace("\n", ""))

            debug_context = {
                "session_id": session.id,
                "template_id": template_id,
                "context_turns": session.context_turns,
                "slot": slot,
                "model_config": {k: v for k, v in model_config.items() if k != "api_key"},
                "generate_params": {"word_count": word_count, "version_count": version_count, "topic": topic},
            }
            ai_meta = {
                "type": "generate",
                "generate_group_id": group_id,
                "version_index": v_idx,
                "version_total": version_count,
                "word_count": word_cnt,
                "token_count": token_count,
                "duration_ms": duration_ms,
                "model_name": model_name,
                "debug_context": debug_context,
                "debug_request": messages,
                "debug_response": {"content": full_text, "token_count": token_count, "model_name": model_name, "word_count": word_cnt},
            }
            ai_msg = ChatMessage(
                session_id=session.id,
                role="assistant",
                content=full_text,
                token_count=token_count,
                msg_metadata=json.dumps(ai_meta, ensure_ascii=False),
            )
            db.add(ai_msg)
            await db.flush()
            await db.refresh(ai_msg)
            await db.commit()

            yield _sse_event("version_done", {
                "message_id": ai_msg.id,
                "version_index": v_idx,
                "content": full_text,
                "token_count": token_count,
                "word_count": word_cnt,
                "generate_group_id": group_id,
                "model_name": model_name,
                "debug_context": debug_context,
                "debug_request": messages,
                "debug_response": {"content": full_text, "token_count": token_count, "model_name": model_name, "word_count": word_cnt},
            })

        duration_ms = int((time.time() - start_time) * 1000)
        yield _sse_event("done", {
            "generate_group_id": group_id,
            "total_tokens": total_tokens,
            "duration_ms": duration_ms,
            "version_count": version_count,
        })

    except Exception as e:
        logger.error(f"生成失败 session={session.id}: {e}")
        yield _sse_event("error", {"message": str(e)[:500]})


async def regenerate_message_stream(
    db: AsyncSession,
    session_id: int,
    message_id: int,
    slot: str = "default",
    generate_params: dict | None = None,
) -> AsyncGenerator[str, None]:
    """重新生成某条AI消息。"""
    session = await get_session(db, session_id)
    if not session:
        yield _sse_event("error", {"message": "会话不存在"})
        return

    result = await db.execute(
        select(ChatMessage).where(
            ChatMessage.id == message_id,
            ChatMessage.session_id == session_id,
        )
    )
    target_msg = result.scalar_one_or_none()
    if not target_msg or target_msg.role != "assistant":
        yield _sse_event("error", {"message": "消息不存在或不是AI消息"})
        return

    # 如果没传 generate_params，自动从前一条用户消息检测
    if not generate_params:
        all_msgs = await _get_messages(db, session_id)
        prev_user = None
        for m in all_msgs:
            if m.id == message_id:
                break
            if m.role == "user":
                prev_user = m
        if prev_user and prev_user.msg_metadata:
            try:
                meta = json.loads(prev_user.msg_metadata) if isinstance(prev_user.msg_metadata, str) else prev_user.msg_metadata
                if meta.get("type") == "generate":
                    generate_params = {
                        "template_id": meta.get("template_id"),
                        "word_count": meta.get("word_count", 0),
                        "version_count": meta.get("version_count", 1),
                        "topic": prev_user.content,
                    }
            except (json.JSONDecodeError, TypeError):
                pass

    # 删除该消息及之后的所有消息
    later_msgs = await db.execute(
        select(ChatMessage).where(
            ChatMessage.session_id == session_id,
            ChatMessage.id >= message_id,
        )
    )
    for msg in later_msgs.scalars().all():
        await db.delete(msg)
    await db.flush()
    await db.commit()

    model_config = resolve_model_config(slot)
    model_name = model_config.get("name") or model_config.get("model") or slot

    # 有 generate_params → 走生成路径（多版本）
    if generate_params:
        template_id = generate_params.get("template_id") or session.template_id
        version_count = min(max(generate_params.get("version_count", 1), 1), 5)
        word_count = generate_params.get("word_count", 0)
        topic = generate_params.get("topic", "")
        source_text = generate_params.get("source_text", "")
        custom_instruction = generate_params.get("custom_instruction", "")
        group_id = str(uuid.uuid4())

        if template_id:
            system_prompt, user_prompt = await assemble_prompt(
                db, template_id,
                topic=topic, source_text=source_text,
                custom_instruction=custom_instruction, word_count=word_count,
            )
        else:
            system_prompt = "你是一位资深新媒体文案专家。"
            parts = []
            if topic:
                parts.append(f"## 创作主题\n{topic}")
            if source_text:
                parts.append(f"## 原文内容\n{source_text}")
            if custom_instruction:
                parts.append(f"## 额外要求\n{custom_instruction}")
            if word_count > 0:
                parts.append(f"## 字数要求\n请将文案控制在{word_count}字左右。")
            user_prompt = "\n\n".join(parts) if parts else "请根据以上设定生成文案。"

        start_time = time.time()
        total_tokens = 0

        try:
            for v_idx in range(version_count):
                yield _sse_event("version_start", {
                    "version_index": v_idx,
                    "version_total": version_count,
                    "generate_group_id": group_id,
                })

                ver_prompt = user_prompt
                if version_count > 1:
                    ver_prompt += f"\n\n（这是第{v_idx + 1}/{version_count}个版本，请只输出1个完整文案，用与其他版本不同的角度/风格创作）"

                llm_messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": ver_prompt},
                ]

                full_text = ""
                token_count = 0
                async for chunk in stream_chat_messages(llm_messages, slot=slot):
                    full_text += chunk
                    token_count += 1
                    yield _sse_event("token", {"text": chunk, "version_index": v_idx})

                total_tokens += token_count
                duration_ms = int((time.time() - start_time) * 1000)
                word_cnt = len(full_text.replace(" ", "").replace("\n", ""))

                regen_debug_ctx = {
                    "session_id": session_id,
                    "template_id": template_id,
                    "slot": slot,
                    "model_config": {k: v for k, v in model_config.items() if k != "api_key"},
                    "generate_params": {"word_count": word_count, "version_count": version_count, "topic": topic},
                    "is_regenerate": True,
                }
                ai_meta = {
                    "type": "generate",
                    "generate_group_id": group_id,
                    "version_index": v_idx,
                    "version_total": version_count,
                    "word_count": word_cnt,
                    "token_count": token_count,
                    "duration_ms": duration_ms,
                    "model_name": model_name,
                    "debug_context": regen_debug_ctx,
                    "debug_request": llm_messages,
                    "debug_response": {"content": full_text, "token_count": token_count, "model_name": model_name, "word_count": word_cnt},
                }
                ai_msg = ChatMessage(
                    session_id=session_id,
                    role="assistant",
                    content=full_text,
                    token_count=token_count,
                    msg_metadata=json.dumps(ai_meta, ensure_ascii=False),
                )
                db.add(ai_msg)
                await db.flush()
                await db.refresh(ai_msg)
                await db.commit()

                yield _sse_event("version_done", {
                    "message_id": ai_msg.id,
                    "version_index": v_idx,
                    "content": full_text,
                    "token_count": token_count,
                    "word_count": word_cnt,
                    "generate_group_id": group_id,
                    "model_name": model_name,
                    "debug_context": regen_debug_ctx,
                    "debug_request": llm_messages,
                    "debug_response": {"content": full_text, "token_count": token_count, "model_name": model_name, "word_count": word_cnt},
                })

            duration_ms = int((time.time() - start_time) * 1000)
            yield _sse_event("done", {
                "generate_group_id": group_id,
                "total_tokens": total_tokens,
                "duration_ms": duration_ms,
                "version_count": version_count,
            })
        except Exception as e:
            logger.error(f"重新生成(generate)失败 session={session_id}: {e}")
            yield _sse_event("error", {"message": str(e)[:500]})
        return

    # 无 generate_params → 普通对话重新生成
    messages = await _build_messages(db, session)

    full_text = ""
    token_count = 0

    try:
        yield _sse_event("status", {"step": "regenerating"})

        async for chunk in stream_chat_messages(messages, slot=slot):
            full_text += chunk
            token_count += 1
            yield _sse_event("token", {"text": chunk})

        regen_chat_debug_ctx = {
            "session_id": session_id,
            "template_id": session.template_id,
            "context_turns": session.context_turns,
            "slot": slot,
            "model_config": {k: v for k, v in model_config.items() if k != "api_key"},
            "is_regenerate": True,
        }
        regen_meta = {
            "type": "chat",
            "token_count": token_count,
            "model_name": model_name,
            "debug_context": regen_chat_debug_ctx,
            "debug_request": messages,
            "debug_response": {"content": full_text, "token_count": token_count, "model_name": model_name},
        }
        ai_msg = ChatMessage(
            session_id=session_id,
            role="assistant",
            content=full_text,
            token_count=token_count,
            msg_metadata=json.dumps(regen_meta, ensure_ascii=False),
        )
        db.add(ai_msg)
        await db.flush()
        await db.refresh(ai_msg)
        await db.commit()

        yield _sse_event("done", {
            "message_id": ai_msg.id,
            "content": full_text,
            "token_count": token_count,
            "model_name": model_name,
            "debug_context": regen_chat_debug_ctx,
            "debug_request": messages,
            "debug_response": {"content": full_text, "token_count": token_count, "model_name": model_name},
        })

    except Exception as e:
        logger.error(f"重新生成失败 session={session_id} msg={message_id}: {e}")
        yield _sse_event("error", {"message": str(e)[:500]})


async def send_message_multi_model_stream(
    db: AsyncSession,
    session_id: int,
    content: str,
    slots: list[str],
    attachments: list[dict] | None = None,
    generate_params: dict | None = None,
) -> AsyncGenerator[str, None]:
    """多模型并行对话流式生成 — 同一条用户消息，多个模型同时回复。"""
    session = await get_session(db, session_id)
    if not session:
        yield _sse_event("error", {"message": "会话不存在"})
        return

    # 保存用户消息
    msg_type = "generate" if generate_params else "chat"
    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=content,
        attachments=json.dumps(attachments, ensure_ascii=False) if attachments else "[]",
        msg_metadata=json.dumps({"type": msg_type}, ensure_ascii=False),
    )
    db.add(user_msg)
    await db.flush()
    await db.refresh(user_msg)
    await _auto_title(db, session, content)
    await db.commit()

    yield _sse_event("user_message", {"id": user_msg.id, "content": content})

    # 有 generate_params → 不携带历史上下文，独立生成（与单模型 _generate_in_chat 一致）
    if generate_params:
        template_id = generate_params.get("template_id") or session.template_id
        word_count = generate_params.get("word_count", 0)
        topic = generate_params.get("topic", "") or content
        source_text = generate_params.get("source_text", "")
        custom_instruction = generate_params.get("custom_instruction", "")

        if template_id:
            system_prompt, user_prompt = await assemble_prompt(
                db, template_id,
                topic=topic,
                source_text=source_text,
                custom_instruction=custom_instruction,
                word_count=word_count,
            )
        else:
            system_prompt = "你是一位资深新媒体文案专家。"
            parts = []
            if topic:
                parts.append(f"## 创作主题\n{topic}")
            if source_text:
                parts.append(f"## 原文内容\n{source_text}")
            if custom_instruction:
                parts.append(f"## 额外要求\n{custom_instruction}")
            if word_count > 0:
                parts.append(f"## 字数要求\n请将文案控制在{word_count}字左右。")
            user_prompt = "\n\n".join(parts) if parts else "请根据以上设定生成文案。"

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
    else:
        # 普通对话 → 携带历史上下文
        messages = await _build_messages(db, session)

    compare_group_id = str(uuid.uuid4())
    queue: asyncio.Queue = asyncio.Queue()

    async def _run_slot(slot: str):
        """单个模型的生成任务，结果推入共享队列。"""
        mc = resolve_model_config(slot)
        mn = mc.get("name") or mc.get("model") or slot
        await queue.put(("model_start", {"slot": slot, "model_name": mn}))
        full_text = ""
        token_count = 0
        try:
            async for chunk in stream_chat_messages(messages, slot=slot):
                full_text += chunk
                token_count += 1
                await queue.put(("token", {"text": chunk, "slot": slot}))

            compare_debug_ctx = {
                "session_id": session.id,
                "template_id": session.template_id,
                "context_turns": session.context_turns,
                "slot": slot,
                "model_config": {k: v for k, v in mc.items() if k != "api_key"},
                "is_compare": True,
            }
            ai_msg = ChatMessage(
                session_id=session.id,
                role="assistant",
                content=full_text,
                token_count=token_count,
                msg_metadata=json.dumps({
                    "type": "chat",
                    "token_count": token_count,
                    "model_name": mn,
                    "compare_group_id": compare_group_id,
                    "debug_context": compare_debug_ctx,
                    "debug_request": messages,
                    "debug_response": {"content": full_text, "token_count": token_count, "model_name": mn},
                }, ensure_ascii=False),
            )
            db.add(ai_msg)
            await db.flush()
            await db.refresh(ai_msg)
            await db.commit()

            await queue.put(("model_done", {
                "slot": slot,
                "message_id": ai_msg.id,
                "content": full_text,
                "token_count": token_count,
                "model_name": mn,
                "debug_context": compare_debug_ctx,
                "debug_request": messages,
                "debug_response": {"content": full_text, "token_count": token_count, "model_name": mn},
            }))
        except Exception as e:
            logger.error(f"多模型生成失败 slot={slot}: {e}")
            await queue.put(("model_error", {"slot": slot, "message": str(e)[:500]}))

    # 并行启动所有模型
    tasks = [asyncio.create_task(_run_slot(s)) for s in slots]

    done_count = 0
    total = len(slots)

    while done_count < total:
        try:
            event_type, data = await asyncio.wait_for(queue.get(), timeout=120)
            if event_type == "model_start":
                data["compare_group_id"] = compare_group_id
            yield _sse_event(event_type, data)
            if event_type in ("model_done", "model_error"):
                done_count += 1
        except asyncio.TimeoutError:
            yield _sse_event("error", {"message": "生成超时"})
            for t in tasks:
                t.cancel()
            return

    yield _sse_event("done", {"slots_count": total, "compare_group_id": compare_group_id})


async def _auto_title(db: AsyncSession, session: ChatSession, content: str):
    """第一条消息时自动设置会话标题（截取前20字）。"""
    if session.title and session.title != "新对话":
        return
    title = content.strip().replace("\n", " ")[:20]
    if title:
        session.title = title
        await db.flush()


# ══════════════════════════════════════════════════════
# 内部辅助
# ══════════════════════════════════════════════════════

async def _build_messages(db: AsyncSession, session: ChatSession) -> list[dict]:
    """构建完整的messages数组给LLM。

    结构：[system(企业画像+模板模块), ...历史消息(按context_turns截断)]
    """
    # 模板模块 + 企业画像（仅有模板时注入画像，纯对话不注入）
    template_id = session.template_id
    system_parts = []
    if template_id:
        fields = await get_fields(db)
        profile_text = profile_to_prompt_text(fields)
        if profile_text:
            system_parts.append(profile_text)
        modules = await get_template_modules(db, template_id)
        for m in modules:
            system_parts.append(f"## {m.name}\n{m.prompt_text}")
    if not system_parts:
        system_parts.append("你是一位资深新媒体文案专家。")

    system_prompt = "\n\n".join(system_parts)
    messages = [{"role": "system", "content": system_prompt}]

    # 历史消息（上下文截断）
    history = await _get_messages(db, session.id)
    context_turns = getattr(session, "context_turns", 4) or 4
    if context_turns > 0 and len(history) > context_turns * 2:
        history = history[-(context_turns * 2):]

    for msg in history:
        # 解析消息类型
        meta = json.loads(msg.msg_metadata) if msg.msg_metadata else {}
        msg_type = meta.get("type", "chat")

        # source_text 压缩为摘要，避免占满上下文窗口
        if msg_type == "source_text":
            summary = msg.content[:50] + f"...（共{len(msg.content)}字）"
            messages.append({"role": msg.role, "content": f"[已提取原文] {summary}"})
            continue

        att_list = json.loads(msg.attachments) if msg.attachments else []
        image_atts = [a for a in att_list if a.get("type") == "image"]
        if image_atts:
            content = [{"type": "text", "text": msg.content}]
            for att in image_atts:
                content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:{att['media_type']};base64,{att['data']}"},
                })
            messages.append({"role": msg.role, "content": content})
        else:
            messages.append({"role": msg.role, "content": msg.content})

    return messages
