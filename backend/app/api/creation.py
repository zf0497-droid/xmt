"""文案创作API — 提示词管理 + 模块管理 + 企业画像 + 生成 + 对话 + 文案库 + 视频文案提取。"""

import json
import logging
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services import creation_service
from app.services import template_service, company_profile_service, chat_service, content_library_service
from app.services.video_extract_service import extract_text_stream, extract_file_stream, detect_platform
from app.services.llm_streaming_service import get_available_model_slots

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/creation", tags=["creation"])


# ══════════════════════════════════════════════════════
# Pydantic Schemas
# ══════════════════════════════════════════════════════

class ReorderRequest(BaseModel):
    ids: List[int]


class RegenerateRequest(BaseModel):
    model_config = {"protected_namespaces": ()}
    model_slot: str = "default"
    generate_params: Optional[dict] = None


class ExtractRequest(BaseModel):
    url: str


# --- 提示词相关 ---

class PromptCreate(BaseModel):
    name: str
    slug: str
    description: str = ""
    icon: str = "FileText"
    is_active: bool = True
    sort_order: int = 0
    default_word_count: int = 0
    default_version_count: int = 1
    requires_source: bool = False


class PromptUpdate(BaseModel):
    name: Optional[str] = None
    slug: Optional[str] = None
    description: Optional[str] = None
    icon: Optional[str] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None
    default_word_count: Optional[int] = None
    default_version_count: Optional[int] = None
    requires_source: Optional[bool] = None


class PromptModuleCreate(BaseModel):
    name: str
    description: str = ""
    prompt_text: str
    is_required: bool = False
    sort_order: int = 0


class PromptModuleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    prompt_text: Optional[str] = None
    is_required: Optional[bool] = None
    sort_order: Optional[int] = None


# --- 企业画像（动态字段） ---

class ProfileFieldCreate(BaseModel):
    field_name: str
    field_value: str = ""
    sort_order: int = 0

class ProfileFieldUpdate(BaseModel):
    field_name: Optional[str] = None
    field_value: Optional[str] = None
    sort_order: Optional[int] = None


# --- 生成 ---

class GenerateRequest(BaseModel):
    model_config = {"protected_namespaces": ()}
    template_id: int
    model_slot: str = "default"
    version_count: int = 1
    word_count: int = 0
    topic: str = ""
    source_text: str = ""
    source_url: str = ""
    custom_instruction: str = ""


# --- 对话 ---

class ChatSessionCreate(BaseModel):
    model_config = {"protected_namespaces": ()}
    template_id: Optional[int] = None
    task_id: Optional[int] = None
    title: Optional[str] = None
    model_slot: str = "default"
    context_turns: int = 4


class ChatSessionUpdate(BaseModel):
    model_config = {"protected_namespaces": ()}
    model_slot: Optional[str] = None
    title: Optional[str] = None
    context_turns: Optional[int] = None


class ChatMessageSend(BaseModel):
    model_config = {"protected_namespaces": ()}
    content: str
    model_slot: str = "default"
    model_slots: Optional[List[str]] = None
    attachments: list[dict] = []
    generate_params: Optional[dict] = None  # {template_id, word_count, version_count, topic, source_text, source_url, custom_instruction}
    source_text_meta: Optional[dict] = None  # {type: "source_text", platform, word_count}


class MessageToLibraryRequest(BaseModel):
    category_id: int
    title: Optional[str] = None


# --- 文案库 ---

class ContentCategoryCreate(BaseModel):
    name: str
    sort_order: int = 0


class ContentCategoryUpdate(BaseModel):
    name: Optional[str] = None
    sort_order: Optional[int] = None


class ContentItemCreate(BaseModel):
    title: str = ""
    content: str
    category_id: int
    tags: list[str] = []


class ContentItemUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    category_id: Optional[int] = None
    tags: Optional[list[str]] = None
    is_active: Optional[bool] = None


class ResolveRefsRequest(BaseModel):
    text: str


# ══════════════════════════════════════════════════════
# 提示词管理（原"模板"）
# ══════════════════════════════════════════════════════

@router.get("/prompts")
async def list_prompts(db: AsyncSession = Depends(get_db)):
    """获取所有提示词。"""
    prompts = await template_service.get_templates(db)
    return [_prompt_to_dict(t) for t in prompts]


@router.post("/prompts")
async def create_prompt(body: PromptCreate, db: AsyncSession = Depends(get_db)):
    """创建提示词。"""
    tpl = await template_service.create_template(db, body.model_dump())
    return _prompt_to_dict(tpl)


@router.put("/prompts/{prompt_id}")
async def update_prompt(prompt_id: int, body: PromptUpdate, db: AsyncSession = Depends(get_db)):
    """更新提示词。"""
    data = {k: v for k, v in body.model_dump().items() if v is not None}
    if not data:
        raise HTTPException(status_code=400, detail="没有要更新的字段")
    tpl = await template_service.update_template(db, prompt_id, data)
    if not tpl:
        raise HTTPException(status_code=404, detail="提示词不存在")
    return _prompt_to_dict(tpl)


@router.delete("/prompts/{prompt_id}")
async def delete_prompt(prompt_id: int, db: AsyncSession = Depends(get_db)):
    """删除提示词（内置不可删）。"""
    try:
        ok = await template_service.delete_template(db, prompt_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not ok:
        raise HTTPException(status_code=404, detail="提示词不存在")
    return {"ok": True}


@router.post("/prompts/{prompt_id}/clone")
async def clone_prompt(prompt_id: int, db: AsyncSession = Depends(get_db)):
    """克隆提示词。"""
    tpl = await template_service.clone_template(db, prompt_id)
    if not tpl:
        raise HTTPException(status_code=404, detail="提示词不存在")
    return _prompt_to_dict(tpl)


@router.post("/prompts/seed")
async def seed_prompts(db: AsyncSession = Depends(get_db)):
    """初始化预置提示词。"""
    await template_service.seed_builtin_templates(db)
    return {"ok": True, "message": "预置提示词已初始化"}


@router.post("/prompts/reorder")
async def reorder_prompts(body: ReorderRequest, db: AsyncSession = Depends(get_db)):
    """批量排序提示词。"""
    await template_service.reorder_templates(db, body.ids)
    return {"ok": True}


# ══════════════════════════════════════════════════════
# 提示词模块管理
# ══════════════════════════════════════════════════════

@router.get("/prompts/{prompt_id}/modules")
async def list_prompt_modules(prompt_id: int, db: AsyncSession = Depends(get_db)):
    """获取提示词下所有模块。"""
    modules = await template_service.get_template_modules(db, prompt_id)
    return [_module_to_dict(m) for m in modules]


@router.post("/prompts/{prompt_id}/modules")
async def create_prompt_module(
    prompt_id: int, body: PromptModuleCreate, db: AsyncSession = Depends(get_db),
):
    """添加模块到提示词。"""
    mod = await template_service.create_template_module(db, prompt_id, body.model_dump())
    return _module_to_dict(mod)


@router.put("/prompts/{prompt_id}/modules/{module_id}")
async def update_prompt_module(
    prompt_id: int, module_id: int, body: PromptModuleUpdate, db: AsyncSession = Depends(get_db),
):
    """更新提示词模块。"""
    data = {k: v for k, v in body.model_dump().items() if v is not None}
    if not data:
        raise HTTPException(status_code=400, detail="没有要更新的字段")
    mod = await template_service.update_template_module(db, prompt_id, module_id, data)
    if not mod:
        raise HTTPException(status_code=404, detail="模块不存在")
    return _module_to_dict(mod)


@router.delete("/prompts/{prompt_id}/modules/{module_id}")
async def delete_prompt_module(
    prompt_id: int, module_id: int, db: AsyncSession = Depends(get_db),
):
    """删除提示词模块。"""
    ok = await template_service.delete_template_module(db, prompt_id, module_id)
    if not ok:
        raise HTTPException(status_code=404, detail="模块不存在")
    return {"ok": True}


@router.post("/prompts/{prompt_id}/modules/reorder")
async def reorder_prompt_modules(
    prompt_id: int, body: ReorderRequest, db: AsyncSession = Depends(get_db),
):
    """批量排序提示词模块。"""
    await template_service.reorder_template_modules(db, prompt_id, body.ids)
    return {"ok": True}


# ══════════════════════════════════════════════════════
# 文案库 — 分类管理
# ══════════════════════════════════════════════════════

@router.get("/content-categories")
async def list_content_categories(db: AsyncSession = Depends(get_db)):
    """获取所有文案分类。"""
    cats = await content_library_service.get_categories(db)
    return [_category_to_dict(c) for c in cats]


@router.post("/content-categories")
async def create_content_category(body: ContentCategoryCreate, db: AsyncSession = Depends(get_db)):
    """创建文案分类。"""
    cat = await content_library_service.create_category(db, body.model_dump())
    return _category_to_dict(cat)


@router.put("/content-categories/{category_id}")
async def update_content_category(category_id: int, body: ContentCategoryUpdate, db: AsyncSession = Depends(get_db)):
    """更新文案分类。"""
    data = {k: v for k, v in body.model_dump().items() if v is not None}
    if not data:
        raise HTTPException(status_code=400, detail="没有要更新的字段")
    cat = await content_library_service.update_category(db, category_id, data)
    if not cat:
        raise HTTPException(status_code=404, detail="分类不存在")
    return _category_to_dict(cat)


@router.delete("/content-categories/{category_id}")
async def delete_content_category(category_id: int, db: AsyncSession = Depends(get_db)):
    """删除文案分类（内置不可删）。"""
    try:
        ok = await content_library_service.delete_category(db, category_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not ok:
        raise HTTPException(status_code=404, detail="分类不存在")
    return {"ok": True}


# ══════════════════════════════════════════════════════
# 文案库 — 文案管理
# ══════════════════════════════════════════════════════

@router.get("/contents")
async def list_contents(
    category_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """获取文案列表（支持分类筛选和搜索）。"""
    items = await content_library_service.get_contents(db, category_id=category_id, search=search)
    return [_content_to_dict(i) for i in items]


@router.post("/contents")
async def create_content(body: ContentItemCreate, db: AsyncSession = Depends(get_db)):
    """创建文案。"""
    item = await content_library_service.create_content(db, body.model_dump())
    return _content_to_dict(item)


class ContentBatchCreate(BaseModel):
    texts: list[str]
    category_id: int


@router.post("/contents/batch")
async def batch_create_contents(body: ContentBatchCreate, db: AsyncSession = Depends(get_db)):
    """批量创建文案（每段文本一条）。"""
    items = []
    for text in body.texts:
        text = text.strip()
        if not text:
            continue
        item = await content_library_service.create_content(db, {
            "title": "",
            "content": text,
            "category_id": body.category_id,
        })
        items.append(_content_to_dict(item))
    return items


@router.put("/contents/{content_id}")
async def update_content(content_id: int, body: ContentItemUpdate, db: AsyncSession = Depends(get_db)):
    """更新文案。"""
    data = {k: v for k, v in body.model_dump().items() if v is not None}
    if not data:
        raise HTTPException(status_code=400, detail="没有要更新的字段")
    item = await content_library_service.update_content(db, content_id, data)
    if not item:
        raise HTTPException(status_code=404, detail="文案不存在")
    return _content_to_dict(item)


@router.delete("/contents/{content_id}")
async def delete_content(content_id: int, db: AsyncSession = Depends(get_db)):
    """删除文案。"""
    ok = await content_library_service.delete_content(db, content_id)
    if not ok:
        raise HTTPException(status_code=404, detail="文案不存在")
    return {"ok": True}


# ══════════════════════════════════════════════════════
# 文案引用解析
# ══════════════════════════════════════════════════════

@router.post("/resolve-refs")
async def resolve_refs(body: ResolveRefsRequest, db: AsyncSession = Depends(get_db)):
    """解析文本中的 {{ref:ID}} 标记，返回引用的文案信息。"""
    refs = await content_library_service.resolve_content_refs(db, body.text)
    return refs


# ══════════════════════════════════════════════════════
# 文案生成（SSE流式）
# ══════════════════════════════════════════════════════

@router.post("/generate")
async def generate(body: GenerateRequest, db: AsyncSession = Depends(get_db)):
    """文案生成（提示词驱动，SSE流式）。"""
    if body.version_count < 1 or body.version_count > 10:
        raise HTTPException(status_code=400, detail="版本数量需在1-10之间")

    tpl = await template_service.get_template(db, body.template_id)
    if not tpl:
        raise HTTPException(status_code=404, detail="提示词不存在")

    return StreamingResponse(
        creation_service.generate_stream(
            db=db,
            template_id=body.template_id,
            model_slot=body.model_slot,
            version_count=body.version_count,
            word_count=body.word_count,
            topic=body.topic,
            source_text=body.source_text,
            source_url=body.source_url,
            custom_instruction=body.custom_instruction,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ══════════════════════════════════════════════════════
# 视频文案提取（SSE流式）
# ══════════════════════════════════════════════════════

@router.post("/extract")
async def extract_video_text(body: ExtractRequest):
    """从视频URL提取文案（SSE流式）。"""
    if not body.url:
        raise HTTPException(status_code=400, detail="请提供视频链接")

    return StreamingResponse(
        extract_text_stream(body.url),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/extract-file")
async def extract_file_text(file: UploadFile = File(...)):
    """从上传的音视频文件提取文案（SSE流式）。"""
    import os
    import tempfile

    if not file.filename:
        raise HTTPException(status_code=400, detail="请上传文件")

    max_size = 200 * 1024 * 1024
    content = await file.read()
    if len(content) > max_size:
        raise HTTPException(status_code=400, detail="文件大小不能超过200MB")

    ext = os.path.splitext(file.filename)[1] or ".tmp"
    tmp = tempfile.NamedTemporaryFile(suffix=ext, delete=False)
    try:
        tmp.write(content)
        tmp.close()
        tmp_path = tmp.name

        async def _stream_and_cleanup():
            try:
                async for chunk in extract_file_stream(tmp_path, file.filename or ""):
                    yield chunk
            finally:
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass

        return StreamingResponse(
            _stream_and_cleanup(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )
    except Exception:
        try:
            os.unlink(tmp.name)
        except Exception:
            pass
        raise


@router.get("/detect-platform")
async def detect_video_platform(url: str = Query(..., description="视频链接")):
    """检测视频链接的平台。"""
    platform = detect_platform(url)
    return {"platform": platform, "url": url}


# ══════════════════════════════════════════════════════
# 创作历史
# ══════════════════════════════════════════════════════

@router.get("/tasks")
async def list_tasks(
    task_type: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """获取创作任务列表。"""
    tasks = await creation_service.get_tasks(db, task_type=task_type, limit=limit, offset=offset)
    return [_task_to_dict(t) for t in tasks]


@router.get("/tasks/{task_id}")
async def get_task(task_id: int, db: AsyncSession = Depends(get_db)):
    task = await creation_service.get_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return _task_to_dict(task)


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int, db: AsyncSession = Depends(get_db)):
    ok = await creation_service.delete_task(db, task_id)
    if not ok:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {"ok": True}


# ══════════════════════════════════════════════════════
# 工具接口
# ══════════════════════════════════════════════════════

@router.get("/models")
async def list_models():
    """获取可用的模型槽位。"""
    return get_available_model_slots()


@router.post("/count-tokens")
async def count_tokens(body: dict):
    texts = body.get("texts", [])
    results = []
    for t in texts:
        chars = len(t)
        estimated_tokens = int(chars * 1.5)
        results.append({"chars": chars, "tokens": estimated_tokens})
    return {"results": results}


# ══════════════════════════════════════════════════════
# 企业画像（动态字段）
# ══════════════════════════════════════════════════════

@router.get("/profile-fields")
async def list_profile_fields(db: AsyncSession = Depends(get_db)):
    """获取所有企业画像字段。"""
    fields = await company_profile_service.get_fields(db)
    return [_field_to_dict(f) for f in fields]


@router.post("/profile-fields")
async def create_profile_field(body: ProfileFieldCreate, db: AsyncSession = Depends(get_db)):
    """创建企业画像字段。"""
    field = await company_profile_service.create_field(db, body.model_dump())
    return _field_to_dict(field)


@router.put("/profile-fields/{field_id}")
async def update_profile_field(field_id: int, body: ProfileFieldUpdate, db: AsyncSession = Depends(get_db)):
    """更新企业画像字段。"""
    data = {k: v for k, v in body.model_dump().items() if v is not None}
    if not data:
        raise HTTPException(status_code=400, detail="没有要更新的字段")
    field = await company_profile_service.update_field(db, field_id, data)
    if not field:
        raise HTTPException(status_code=404, detail="字段不存在")
    return _field_to_dict(field)


@router.delete("/profile-fields/{field_id}")
async def delete_profile_field(field_id: int, db: AsyncSession = Depends(get_db)):
    """删除企业画像字段。"""
    ok = await company_profile_service.delete_field(db, field_id)
    if not ok:
        raise HTTPException(status_code=404, detail="字段不存在")
    return {"ok": True}


@router.post("/profile-fields/reorder")
async def reorder_profile_fields(body: ReorderRequest, db: AsyncSession = Depends(get_db)):
    """批量排序企业画像字段。"""
    await company_profile_service.reorder_fields(db, body.ids)
    return {"ok": True}


# ══════════════════════════════════════════════════════
# 对话
# ══════════════════════════════════════════════════════

@router.post("/chat/sessions")
async def create_chat_session(body: ChatSessionCreate, db: AsyncSession = Depends(get_db)):
    session = await chat_service.create_session(
        db, template_id=body.template_id, task_id=body.task_id, title=body.title,
        model_slot=body.model_slot, context_turns=body.context_turns,
    )
    return _session_to_dict(session)


@router.get("/chat/sessions")
async def list_chat_sessions(
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    sessions = await chat_service.get_sessions(db, limit=limit)
    return [_session_to_dict(s) for s in sessions]


@router.get("/chat/sessions/{session_id}")
async def get_chat_session(session_id: int, db: AsyncSession = Depends(get_db)):
    data = await chat_service.get_session_with_messages(db, session_id)
    if not data:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {
        "session": _session_to_dict(data["session"]),
        "messages": [_message_to_dict(m) for m in data["messages"]],
    }


@router.delete("/chat/sessions/{session_id}")
async def delete_chat_session(session_id: int, db: AsyncSession = Depends(get_db)):
    ok = await chat_service.delete_session(db, session_id)
    if not ok:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"ok": True}


@router.post("/chat/sessions/{session_id}/messages")
async def send_chat_message(
    session_id: int, body: ChatMessageSend, db: AsyncSession = Depends(get_db),
):
    # source_text_meta：仅保存提取文案消息，不走LLM
    if body.source_text_meta:
        msg = await chat_service.save_source_text_message(
            db, session_id, body.content, body.source_text_meta,
        )
        if not msg:
            raise HTTPException(status_code=404, detail="会话不存在")
        return {"id": msg.id, "ok": True}

    if not body.content.strip() and not body.generate_params:
        raise HTTPException(status_code=400, detail="消息内容不能为空")

    # 多模型并行对话
    if body.model_slots and len(body.model_slots) > 1:
        return StreamingResponse(
            chat_service.send_message_multi_model_stream(
                db=db, session_id=session_id, content=body.content,
                slots=body.model_slots[:3],  # 最多3个模型
                attachments=body.attachments or None,
                generate_params=body.generate_params,
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return StreamingResponse(
        chat_service.send_message_stream(
            db=db, session_id=session_id, content=body.content,
            slot=body.model_slot, attachments=body.attachments or None,
            generate_params=body.generate_params,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.patch("/chat/sessions/{session_id}")
async def update_chat_session(
    session_id: int, body: ChatSessionUpdate, db: AsyncSession = Depends(get_db),
):
    data = {k: v for k, v in body.model_dump().items() if v is not None}
    if not data:
        raise HTTPException(status_code=400, detail="没有要更新的字段")
    session = await chat_service.update_session(db, session_id, data)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    return _session_to_dict(session)


class MessageEditRequest(BaseModel):
    content: str


@router.get("/chat/sessions/{session_id}/messages/{message_id}")
async def get_chat_message(
    session_id: int, message_id: int, db: AsyncSession = Depends(get_db),
):
    from app.models import ChatMessage as CM
    result = await db.execute(
        select(CM).where(CM.id == message_id, CM.session_id == session_id)
    )
    msg = result.scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="消息不存在")
    return _message_to_dict(msg)


@router.put("/chat/sessions/{session_id}/messages/{message_id}")
async def edit_chat_message(
    session_id: int, message_id: int, body: MessageEditRequest, db: AsyncSession = Depends(get_db),
):
    ok = await chat_service.edit_message(db, session_id, message_id, body.content)
    if not ok:
        raise HTTPException(status_code=404, detail="消息不存在")
    return {"ok": True}


@router.delete("/chat/sessions/{session_id}/messages/{message_id}")
async def delete_chat_message(
    session_id: int, message_id: int, db: AsyncSession = Depends(get_db),
):
    ok = await chat_service.delete_message(db, session_id, message_id)
    if not ok:
        raise HTTPException(status_code=404, detail="消息不存在")
    return {"ok": True}


@router.post("/chat/sessions/{session_id}/messages/{message_id}/to-library")
async def message_to_library(
    session_id: int, message_id: int, body: MessageToLibraryRequest, db: AsyncSession = Depends(get_db),
):
    result = await chat_service.message_to_library(db, session_id, message_id, body.category_id, body.title)
    if not result:
        raise HTTPException(status_code=404, detail="消息不存在")
    return result


@router.post("/chat/sessions/{session_id}/messages/{message_id}/regenerate")
async def regenerate_chat_message(
    session_id: int,
    message_id: int,
    body: RegenerateRequest = RegenerateRequest(),
    db: AsyncSession = Depends(get_db),
):
    return StreamingResponse(
        chat_service.regenerate_message_stream(
            db=db, session_id=session_id, message_id=message_id,
            slot=body.model_slot,
            generate_params=body.generate_params,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ══════════════════════════════════════════════════════
# 向后兼容路由（旧路径 → 新路径）
# ══════════════════════════════════════════════════════

@router.get("/templates")
async def list_templates_compat(db: AsyncSession = Depends(get_db)):
    return await list_prompts(db)


@router.post("/generate-unified")
async def generate_unified_compat(body: GenerateRequest, db: AsyncSession = Depends(get_db)):
    return await generate(body, db)


# ══════════════════════════════════════════════════════
# 序列化辅助
# ══════════════════════════════════════════════════════

def _prompt_to_dict(t) -> dict:
    return {
        "id": t.id,
        "name": t.name,
        "slug": t.slug,
        "description": t.description,
        "icon": t.icon,
        "is_builtin": t.is_builtin,
        "is_active": t.is_active,
        "sort_order": t.sort_order,
        "default_word_count": t.default_word_count,
        "default_version_count": t.default_version_count,
        "requires_source": getattr(t, "requires_source", False) or False,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }


def _module_to_dict(m) -> dict:
    return {
        "id": m.id,
        "template_id": m.template_id,
        "name": m.name,
        "description": m.description,
        "prompt_text": m.prompt_text,
        "is_required": m.is_required,
        "sort_order": m.sort_order,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "updated_at": m.updated_at.isoformat() if m.updated_at else None,
    }


def _task_to_dict(t) -> dict:
    return {
        "id": t.id,
        "task_type": t.task_type,
        "status": t.status,
        "model_slot": t.model_slot,
        "module_ids": json.loads(t.module_ids) if t.module_ids else [],
        "topic": t.topic,
        "custom_instruction": t.custom_instruction,
        "version_count": t.version_count,
        "source_text": t.source_text,
        "source_url": t.source_url,
        "source_platform": t.source_platform,
        "result_versions": json.loads(t.result_versions) if t.result_versions else [],
        "total_tokens": t.total_tokens,
        "duration_ms": t.duration_ms,
        "error_message": t.error_message,
        "template_id": t.template_id,
        "session_id": t.session_id,
        "word_count": t.word_count,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }


def _category_to_dict(c) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "sort_order": c.sort_order,
        "is_builtin": c.is_builtin,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _content_to_dict(i) -> dict:
    return {
        "id": i.id,
        "title": i.title,
        "content": i.content,
        "category_id": i.category_id,
        "tags": json.loads(i.tags) if i.tags else [],
        "is_active": i.is_active,
        "created_at": i.created_at.isoformat() if i.created_at else None,
        "updated_at": i.updated_at.isoformat() if i.updated_at else None,
    }


def _field_to_dict(f) -> dict:
    return {
        "id": f.id,
        "field_name": f.field_name,
        "field_value": f.field_value,
        "sort_order": f.sort_order,
        "is_builtin": f.is_builtin,
        "created_at": f.created_at.isoformat() if f.created_at else None,
        "updated_at": f.updated_at.isoformat() if f.updated_at else None,
    }


def _session_to_dict(s) -> dict:
    return {
        "id": s.id,
        "task_id": s.task_id,
        "template_id": s.template_id,
        "title": s.title,
        "status": s.status,
        "model_slot": getattr(s, "model_slot", "default") or "default",
        "context_turns": getattr(s, "context_turns", 4) or 4,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


def _message_to_dict(m) -> dict:
    raw_meta = getattr(m, "msg_metadata", "{}") or "{}"
    try:
        meta = json.loads(raw_meta) if isinstance(raw_meta, str) else raw_meta
    except (json.JSONDecodeError, TypeError):
        meta = {}
    return {
        "id": m.id,
        "session_id": m.session_id,
        "role": m.role,
        "content": m.content,
        "attachments": json.loads(m.attachments) if m.attachments else [],
        "token_count": m.token_count,
        "metadata": meta,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }
