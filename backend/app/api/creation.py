"""文案创作API — 提示词模块管理 + 原创/二创流式生成 + 视频文案提取。"""

import json
import logging
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services import prompt_module_service, creation_service
from app.services.video_extract_service import extract_text_stream, extract_file_stream, detect_platform
from app.services.llm_streaming_service import get_available_model_slots

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/creation", tags=["creation"])


# ══════════════════════════════════════════════════════
# Pydantic Schemas
# ══════════════════════════════════════════════════════

class ModuleCreate(BaseModel):
    name: str
    slug: str
    category: str = "custom"
    description: str = ""
    prompt_text: str
    is_active: bool = True
    sort_order: int = 0


class ModuleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    prompt_text: Optional[str] = None
    category: Optional[str] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


class ReorderRequest(BaseModel):
    ids: List[int]


class GenerateRequest(BaseModel):
    module_ids: List[int]
    model_slot: str = "default"
    version_count: int = 1
    topic: str = ""
    custom_instruction: str = ""


class RecreateRequest(BaseModel):
    module_ids: List[int]
    model_slot: str = "default"
    version_count: int = 1
    source_text: str
    source_url: str = ""
    source_platform: str = ""
    custom_instruction: str = ""


class ExtractRequest(BaseModel):
    url: str


# ══════════════════════════════════════════════════════
# 模块管理
# ══════════════════════════════════════════════════════

@router.get("/modules")
async def list_modules(
    active_only: bool = Query(False, description="只返回启用的模块"),
    db: AsyncSession = Depends(get_db),
):
    """获取所有提示词模块。"""
    modules = await prompt_module_service.get_modules(db, active_only=active_only)
    return [_module_to_dict(m) for m in modules]


@router.get("/modules/{module_id}")
async def get_module(module_id: int, db: AsyncSession = Depends(get_db)):
    """获取单个模块详情。"""
    module = await prompt_module_service.get_module(db, module_id)
    if not module:
        raise HTTPException(status_code=404, detail="模块不存在")
    return _module_to_dict(module)


@router.post("/modules")
async def create_module(body: ModuleCreate, db: AsyncSession = Depends(get_db)):
    """创建自定义模块。"""
    data = body.model_dump()
    module = await prompt_module_service.create_module(db, data)
    return _module_to_dict(module)


@router.put("/modules/{module_id}")
async def update_module(
    module_id: int,
    body: ModuleUpdate,
    db: AsyncSession = Depends(get_db),
):
    """更新模块。"""
    data = {k: v for k, v in body.model_dump().items() if v is not None}
    if not data:
        raise HTTPException(status_code=400, detail="没有要更新的字段")
    module = await prompt_module_service.update_module(db, module_id, data)
    if not module:
        raise HTTPException(status_code=404, detail="模块不存在")
    return _module_to_dict(module)


@router.delete("/modules/{module_id}")
async def delete_module(module_id: int, db: AsyncSession = Depends(get_db)):
    """删除模块（内置模块不可删）。"""
    try:
        ok = await prompt_module_service.delete_module(db, module_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not ok:
        raise HTTPException(status_code=404, detail="模块不存在")
    return {"ok": True}


@router.post("/modules/reorder")
async def reorder_modules(body: ReorderRequest, db: AsyncSession = Depends(get_db)):
    """批量排序模块。"""
    await prompt_module_service.reorder_modules(db, body.ids)
    return {"ok": True}


@router.post("/modules/seed")
async def seed_modules(db: AsyncSession = Depends(get_db)):
    """手动触发种子数据初始化。"""
    await prompt_module_service.seed_builtin_modules(db)
    return {"ok": True, "message": "内置模块已初始化"}


# ══════════════════════════════════════════════════════
# 文案生成（SSE流式）
# ══════════════════════════════════════════════════════

@router.post("/generate")
async def generate(body: GenerateRequest, db: AsyncSession = Depends(get_db)):
    """原创文案生成（SSE流式）。"""
    if not body.module_ids:
        raise HTTPException(status_code=400, detail="请至少选择一个提示词模块")
    if body.version_count < 1 or body.version_count > 10:
        raise HTTPException(status_code=400, detail="版本数量需在1-10之间")

    return StreamingResponse(
        creation_service.generate_stream(
            db=db,
            module_ids=body.module_ids,
            model_slot=body.model_slot,
            version_count=body.version_count,
            topic=body.topic,
            custom_instruction=body.custom_instruction,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/recreate")
async def recreate(body: RecreateRequest, db: AsyncSession = Depends(get_db)):
    """二创文案生成（SSE流式）。"""
    if not body.module_ids:
        raise HTTPException(status_code=400, detail="请至少选择一个提示词模块")
    if not body.source_text:
        raise HTTPException(status_code=400, detail="请提供原文内容")
    if body.version_count < 1 or body.version_count > 10:
        raise HTTPException(status_code=400, detail="版本数量需在1-10之间")

    return StreamingResponse(
        creation_service.recreate_stream(
            db=db,
            module_ids=body.module_ids,
            model_slot=body.model_slot,
            version_count=body.version_count,
            source_text=body.source_text,
            source_url=body.source_url,
            source_platform=body.source_platform,
            custom_instruction=body.custom_instruction,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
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

    # 限制文件大小：200MB
    max_size = 200 * 1024 * 1024
    content = await file.read()
    if len(content) > max_size:
        raise HTTPException(status_code=400, detail="文件大小不能超过200MB")

    # 保存临时文件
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
    task_type: Optional[str] = Query(None, description="任务类型: original / recreate"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """获取创作任务列表。"""
    tasks = await creation_service.get_tasks(db, task_type=task_type, limit=limit, offset=offset)
    return [_task_to_dict(t) for t in tasks]


@router.get("/tasks/{task_id}")
async def get_task(task_id: int, db: AsyncSession = Depends(get_db)):
    """获取单个任务详情。"""
    task = await creation_service.get_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return _task_to_dict(task)


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int, db: AsyncSession = Depends(get_db)):
    """删除任务。"""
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
    """粗略估算文本token数（按字符数×1.5估算）。"""
    texts = body.get("texts", [])
    results = []
    for t in texts:
        chars = len(t)
        estimated_tokens = int(chars * 1.5)
        results.append({"chars": chars, "tokens": estimated_tokens})
    return {"results": results}


# ══════════════════════════════════════════════════════
# Prompt预览
# ══════════════════════════════════════════════════════

@router.post("/preview-prompt")
async def preview_prompt(body: GenerateRequest, db: AsyncSession = Depends(get_db)):
    """预览拼装后的完整prompt（不调用LLM）。"""
    system_prompt, user_prompt, snapshot_json = await prompt_module_service.assemble_prompt(
        db, body.module_ids,
        topic=body.topic,
        custom_instruction=body.custom_instruction,
    )
    return {
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "snapshot": json.loads(snapshot_json),
    }


# ══════════════════════════════════════════════════════
# 序列化辅助
# ══════════════════════════════════════════════════════

def _module_to_dict(m) -> dict:
    return {
        "id": m.id,
        "name": m.name,
        "slug": m.slug,
        "category": m.category,
        "description": m.description,
        "prompt_text": m.prompt_text,
        "is_builtin": m.is_builtin,
        "is_active": m.is_active,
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
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }
