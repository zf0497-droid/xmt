"""企业画像服务 — 动态字段CRUD + prompt文本生成。"""

import logging
from typing import Optional, List

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company_profile import CompanyProfileField

logger = logging.getLogger(__name__)

# 默认种子字段
DEFAULT_FIELDS = [
    {"field_name": "企业名称", "sort_order": 0, "is_builtin": True},
    {"field_name": "所属行业", "sort_order": 1, "is_builtin": True},
    {"field_name": "主要产品/服务", "sort_order": 2, "is_builtin": True},
    {"field_name": "目标客户群", "sort_order": 3, "is_builtin": True},
    {"field_name": "品牌调性", "sort_order": 4, "is_builtin": True},
    {"field_name": "核心卖点", "sort_order": 5, "is_builtin": True},
    {"field_name": "其他补充", "sort_order": 6, "is_builtin": True},
]


async def seed_default_fields(db: AsyncSession) -> None:
    """初始化默认字段（仅在无任何字段时执行）。"""
    result = await db.execute(select(CompanyProfileField).limit(1))
    if result.scalar_one_or_none():
        return
    for f in DEFAULT_FIELDS:
        db.add(CompanyProfileField(**f))
    await db.flush()
    logger.info("已初始化企业画像默认字段")


async def get_fields(db: AsyncSession) -> List[CompanyProfileField]:
    """获取所有字段，按sort_order排序。"""
    result = await db.execute(
        select(CompanyProfileField).order_by(CompanyProfileField.sort_order, CompanyProfileField.id)
    )
    return list(result.scalars().all())


async def create_field(db: AsyncSession, data: dict) -> CompanyProfileField:
    """创建字段。"""
    field = CompanyProfileField(**data)
    db.add(field)
    await db.flush()
    await db.refresh(field)
    return field


async def update_field(db: AsyncSession, field_id: int, data: dict) -> Optional[CompanyProfileField]:
    """更新字段。"""
    result = await db.execute(select(CompanyProfileField).where(CompanyProfileField.id == field_id))
    field = result.scalar_one_or_none()
    if not field:
        return None
    for k, v in data.items():
        if hasattr(field, k):
            setattr(field, k, v)
    await db.flush()
    await db.refresh(field)
    return field


async def delete_field(db: AsyncSession, field_id: int) -> bool:
    """删除字段。"""
    result = await db.execute(select(CompanyProfileField).where(CompanyProfileField.id == field_id))
    field = result.scalar_one_or_none()
    if not field:
        return False
    await db.delete(field)
    await db.flush()
    return True


async def reorder_fields(db: AsyncSession, ids: List[int]) -> None:
    """批量排序字段。"""
    for i, fid in enumerate(ids):
        result = await db.execute(select(CompanyProfileField).where(CompanyProfileField.id == fid))
        field = result.scalar_one_or_none()
        if field:
            field.sort_order = i
    await db.flush()


def profile_to_prompt_text(fields: List[CompanyProfileField]) -> str:
    """将企业画像字段列表转为prompt文本段落。"""
    parts = []
    for f in fields:
        if f.field_value and f.field_value.strip():
            parts.append(f"{f.field_name}：{f.field_value}")
    if not parts:
        return ""
    return "## 企业画像\n" + "\n".join(f"- {p}" for p in parts)
