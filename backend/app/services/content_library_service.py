"""文案库服务 — 分类CRUD、文案CRUD、引用解析、种子数据。"""

import json
import logging
import re
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.content_library import ContentCategory, ContentItem

logger = logging.getLogger(__name__)

# 匹配 {{ref:ID}} 的正则
_REF_PATTERN = re.compile(r"\{\{ref:(\d+)\}\}")


# ══════════════════════════════════════════════════════
# 分类 CRUD
# ══════════════════════════════════════════════════════

async def get_categories(db: AsyncSession):
    q = select(ContentCategory).order_by(ContentCategory.sort_order, ContentCategory.updated_at.desc())
    result = await db.execute(q)
    return result.scalars().all()


async def get_category(db: AsyncSession, category_id: int) -> Optional[ContentCategory]:
    result = await db.execute(select(ContentCategory).where(ContentCategory.id == category_id))
    return result.scalar_one_or_none()


async def create_category(db: AsyncSession, data: dict) -> ContentCategory:
    cat = ContentCategory(**data)
    db.add(cat)
    await db.flush()
    await db.refresh(cat)
    return cat


async def update_category(db: AsyncSession, category_id: int, data: dict) -> Optional[ContentCategory]:
    cat = await get_category(db, category_id)
    if not cat:
        return None
    for k, v in data.items():
        if hasattr(cat, k):
            setattr(cat, k, v)
    await db.flush()
    await db.refresh(cat)
    return cat


async def delete_category(db: AsyncSession, category_id: int) -> bool:
    cat = await get_category(db, category_id)
    if not cat:
        return False
    if cat.is_builtin:
        raise ValueError("内置分类不可删除")
    await db.delete(cat)
    await db.flush()
    return True


# ══════════════════════════════════════════════════════
# 文案 CRUD
# ══════════════════════════════════════════════════════

async def get_contents(db: AsyncSession, category_id: Optional[int] = None, search: Optional[str] = None):
    q = select(ContentItem).where(ContentItem.is_active == True)
    if category_id:
        q = q.where(ContentItem.category_id == category_id)
    if search:
        q = q.where(ContentItem.title.ilike(f"%{search}%") | ContentItem.content.ilike(f"%{search}%"))
    q = q.order_by(ContentItem.updated_at.desc())
    result = await db.execute(q)
    return result.scalars().all()


async def get_content(db: AsyncSession, content_id: int) -> Optional[ContentItem]:
    result = await db.execute(select(ContentItem).where(ContentItem.id == content_id))
    return result.scalar_one_or_none()


async def create_content(db: AsyncSession, data: dict) -> ContentItem:
    if "tags" in data and isinstance(data["tags"], list):
        data["tags"] = json.dumps(data["tags"], ensure_ascii=False)
    item = ContentItem(**data)
    db.add(item)
    await db.flush()
    await db.refresh(item)
    return item


async def update_content(db: AsyncSession, content_id: int, data: dict) -> Optional[ContentItem]:
    item = await get_content(db, content_id)
    if not item:
        return None
    if "tags" in data and isinstance(data["tags"], list):
        data["tags"] = json.dumps(data["tags"], ensure_ascii=False)
    for k, v in data.items():
        if hasattr(item, k):
            setattr(item, k, v)
    await db.flush()
    await db.refresh(item)
    return item


async def delete_content(db: AsyncSession, content_id: int) -> bool:
    item = await get_content(db, content_id)
    if not item:
        return False
    await db.delete(item)
    await db.flush()
    return True


# ══════════════════════════════════════════════════════
# 引用解析
# ══════════════════════════════════════════════════════

async def resolve_content_refs(db: AsyncSession, text: str) -> list[dict]:
    """解析文本中的 {{ref:ID}}，返回引用的文案信息列表。"""
    ids = [int(m) for m in _REF_PATTERN.findall(text)]
    if not ids:
        return []
    result = await db.execute(select(ContentItem).where(ContentItem.id.in_(ids)))
    items = {item.id: item for item in result.scalars().all()}

    # 加载分类名称
    cat_ids = {item.category_id for item in items.values()}
    if cat_ids:
        cat_result = await db.execute(select(ContentCategory).where(ContentCategory.id.in_(cat_ids)))
        cats = {c.id: c.name for c in cat_result.scalars().all()}
    else:
        cats = {}

    refs = []
    for ref_id in ids:
        if ref_id in items:
            item = items[ref_id]
            refs.append({
                "id": item.id,
                "title": item.title,
                "content": item.content,
                "category": cats.get(item.category_id, ""),
                "category_id": item.category_id,
            })
    return refs


async def expand_content_refs(db: AsyncSession, text: str, company_profile=None) -> str:
    """将文本中的 {{ref:ID}} 和 {{company_profile}} 替换为实际内容。"""
    from app.services.company_profile_service import get_fields, profile_to_prompt_text

    # 展开 {{company_profile}}
    if "{{company_profile}}" in text:
        fields = await get_fields(db)
        profile_text = profile_to_prompt_text(fields)
        text = text.replace("{{company_profile}}", profile_text)

    # 展开 {{ref:ID}}
    ids = [int(m) for m in _REF_PATTERN.findall(text)]
    if not ids:
        return text
    result = await db.execute(select(ContentItem).where(ContentItem.id.in_(ids)))
    items = {item.id: item.content for item in result.scalars().all()}

    def replacer(match):
        ref_id = int(match.group(1))
        return items.get(ref_id, match.group(0))

    return _REF_PATTERN.sub(replacer, text)


# ══════════════════════════════════════════════════════
# 种子数据
# ══════════════════════════════════════════════════════

BUILTIN_CATEGORIES = [
    {"name": "爆款开头", "sort_order": 0, "is_builtin": True},
    {"name": "优质结尾", "sort_order": 1, "is_builtin": True},
    {"name": "信任话术", "sort_order": 2, "is_builtin": True},
]


async def seed_builtin_categories(db: AsyncSession):
    """初始化内置文案分类（已存在则跳过）。"""
    for data in BUILTIN_CATEGORIES:
        existing = await db.execute(
            select(ContentCategory).where(
                ContentCategory.name == data["name"],
                ContentCategory.is_builtin == True,
            )
        )
        if existing.scalar_one_or_none() is None:
            db.add(ContentCategory(**data))
            logger.info(f"创建内置文案分类: {data['name']}")
    await db.flush()
