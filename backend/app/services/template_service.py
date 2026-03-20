"""模板服务 — 模板CRUD、模块管理、预置种子数据、prompt拼装。"""

import logging
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.prompt_template import PromptTemplate, TemplateModule
from app.services.content_library_service import expand_content_refs

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════
# 模板 CRUD
# ══════════════════════════════════════════════════════

async def get_templates(db: AsyncSession):
    """获取所有模板，按sort_order排序。"""
    q = select(PromptTemplate).where(PromptTemplate.is_active == True).order_by(
        PromptTemplate.sort_order, PromptTemplate.updated_at.desc()
    )
    result = await db.execute(q)
    return result.scalars().all()


async def get_template(db: AsyncSession, template_id: int) -> Optional[PromptTemplate]:
    """获取单个模板。"""
    result = await db.execute(select(PromptTemplate).where(PromptTemplate.id == template_id))
    return result.scalar_one_or_none()


async def create_template(db: AsyncSession, data: dict) -> PromptTemplate:
    """创建模板。"""
    tpl = PromptTemplate(**data)
    db.add(tpl)
    await db.flush()
    await db.refresh(tpl)
    return tpl


async def update_template(db: AsyncSession, template_id: int, data: dict) -> Optional[PromptTemplate]:
    """更新模板。"""
    tpl = await get_template(db, template_id)
    if not tpl:
        return None
    for k, v in data.items():
        if hasattr(tpl, k):
            setattr(tpl, k, v)
    await db.flush()
    await db.refresh(tpl)
    return tpl


async def delete_template(db: AsyncSession, template_id: int) -> bool:
    """删除模板（内置不可删）。"""
    tpl = await get_template(db, template_id)
    if not tpl:
        return False
    if tpl.is_builtin:
        raise ValueError("内置模板不可删除")
    await db.delete(tpl)
    await db.flush()
    return True


async def clone_template(db: AsyncSession, template_id: int) -> Optional[PromptTemplate]:
    """克隆模板（含模块）。"""
    tpl = await get_template(db, template_id)
    if not tpl:
        return None

    # 克隆模板
    new_tpl = PromptTemplate(
        name=f"{tpl.name} (副本)",
        slug=f"{tpl.slug}_copy_{template_id}",
        description=tpl.description,
        icon=tpl.icon,
        is_builtin=False,
        is_active=True,
        sort_order=tpl.sort_order + 1,
        default_word_count=tpl.default_word_count,
        default_version_count=tpl.default_version_count,
    )
    db.add(new_tpl)
    await db.flush()
    await db.refresh(new_tpl)

    # 克隆模块
    modules = await get_template_modules(db, template_id)
    for m in modules:
        new_mod = TemplateModule(
            template_id=new_tpl.id,
            name=m.name,
            description=m.description,
            prompt_text=m.prompt_text,
            is_required=m.is_required,
            sort_order=m.sort_order,
        )
        db.add(new_mod)
    await db.flush()

    return new_tpl


async def reorder_templates(db: AsyncSession, id_list: list[int]):
    """批量更新提示词排序。"""
    for idx, tid in enumerate(id_list):
        await db.execute(
            update(PromptTemplate).where(PromptTemplate.id == tid).values(sort_order=idx)
        )
    await db.flush()


# ══════════════════════════════════════════════════════
# 模板模块 CRUD
# ══════════════════════════════════════════════════════

async def get_template_modules(db: AsyncSession, template_id: int):
    """获取模板下所有模块，按sort_order排序。"""
    q = select(TemplateModule).where(
        TemplateModule.template_id == template_id
    ).order_by(TemplateModule.sort_order, TemplateModule.id)
    result = await db.execute(q)
    return result.scalars().all()


async def create_template_module(db: AsyncSession, template_id: int, data: dict) -> TemplateModule:
    """添加模块到模板。"""
    mod = TemplateModule(template_id=template_id, **data)
    db.add(mod)
    await db.flush()
    await db.refresh(mod)
    return mod


async def update_template_module(
    db: AsyncSession, template_id: int, module_id: int, data: dict
) -> Optional[TemplateModule]:
    """更新模板模块。"""
    result = await db.execute(
        select(TemplateModule).where(
            TemplateModule.id == module_id,
            TemplateModule.template_id == template_id,
        )
    )
    mod = result.scalar_one_or_none()
    if not mod:
        return None
    for k, v in data.items():
        if hasattr(mod, k):
            setattr(mod, k, v)
    await db.flush()
    await db.refresh(mod)
    return mod


async def delete_template_module(db: AsyncSession, template_id: int, module_id: int) -> bool:
    """删除模板模块。"""
    result = await db.execute(
        select(TemplateModule).where(
            TemplateModule.id == module_id,
            TemplateModule.template_id == template_id,
        )
    )
    mod = result.scalar_one_or_none()
    if not mod:
        return False
    await db.delete(mod)
    await db.flush()
    return True


async def reorder_template_modules(db: AsyncSession, template_id: int, id_list: list[int]):
    """批量更新模板模块排序。"""
    for idx, mid in enumerate(id_list):
        await db.execute(
            update(TemplateModule).where(
                TemplateModule.id == mid,
                TemplateModule.template_id == template_id,
            ).values(sort_order=idx)
        )
    await db.flush()


# ══════════════════════════════════════════════════════
# Prompt 拼装
# ══════════════════════════════════════════════════════

async def assemble_prompt(
    db: AsyncSession,
    template_id: int,
    topic: str = "",
    source_text: str = "",
    custom_instruction: str = "",
    word_count: int = 0,
) -> tuple[str, str]:
    """将提示词模块拼装为 system_prompt + user_prompt。

    拼装逻辑：
    1. 各模块 prompt_text（展开文案引用 + 企业画像变量）拼接 → system_prompt
    2. 用户输入（topic / source_text / custom_instruction）→ user_prompt
    3. 字数要求追加到 user_prompt
    """
    modules = await get_template_modules(db, template_id)

    system_parts = []

    for m in modules:
        expanded_text = await expand_content_refs(db, m.prompt_text)
        system_parts.append(f"## {m.name}\n{expanded_text}")

    system_prompt = "\n\n".join(system_parts) if system_parts else "你是一位资深新媒体文案专家。"

    user_parts = []
    if topic:
        user_parts.append(f"## 创作主题\n{topic}")
    if source_text:
        user_parts.append(f"## 原文内容\n{source_text}")
    if custom_instruction:
        user_parts.append(f"## 额外要求\n{custom_instruction}")
    if word_count and word_count > 0:
        user_parts.append(f"## 字数要求\n请将文案控制在{word_count}字左右。")

    user_prompt = "\n\n".join(user_parts) if user_parts else "请根据以上设定生成文案。"

    return system_prompt, user_prompt


# 保持向后兼容的别名
assemble_template_prompt = assemble_prompt


# ══════════════════════════════════════════════════════
# 预置模板种子数据
# ══════════════════════════════════════════════════════

BUILTIN_TEMPLATES = [
    {
        "name": "原创文案",
        "slug": "original",
        "description": "从零开始创作原创短视频文案",
        "icon": "PenTool",
        "is_builtin": True,
        "sort_order": 0,
        "default_word_count": 500,
        "default_version_count": 1,
        "requires_source": False,
        "modules": [
            {
                "name": "创作目标",
                "description": "定义创作方向和目标",
                "prompt_text": (
                    "你是一位资深新媒体文案专家，精通短视频脚本、种草文案、品牌故事创作。\n"
                    "你了解抖音、小红书等平台的内容规则和爆款逻辑。\n"
                    "你的文案风格接地气、有网感，善于用口语化表达打动用户。\n"
                    "请根据用户提供的主题和要求，创作高质量的原创文案。"
                ),
                "is_required": True,
                "sort_order": 0,
            },
            {
                "name": "内容框架",
                "description": "文案结构和内容组织方式",
                "prompt_text": (
                    "文案结构要求：\n"
                    "1. 开头（前3秒）：用痛点直击/反常识/利益前置等方式抓住注意力\n"
                    "2. 中间（核心内容）：围绕主题展开，信息密度高，逻辑清晰\n"
                    "3. 结尾：引导互动/收藏/关注，简洁有力不超过2句话"
                ),
                "is_required": False,
                "sort_order": 1,
            },
            {
                "name": "语气风格",
                "description": "语言风格和表达方式",
                "prompt_text": (
                    "语气风格要求：\n"
                    "- 口语化、像朋友聊天，不要官方腔\n"
                    "- 短句为主，每句不超过20字\n"
                    "- 避免专业术语，用大白话\n"
                    "- 重要信息前加停顿词（「注意」「重点来了」）\n"
                    "- 禁止使用「的」字过多的长句和书面语"
                ),
                "is_required": False,
                "sort_order": 2,
            },
            {
                "name": "输出格式",
                "description": "输出结构要求",
                "prompt_text": (
                    "请按以下格式输出：\n\n"
                    "【标题】\n一个吸引眼球的标题，不超过20字\n\n"
                    "【正文】\n完整的文案内容\n\n"
                    "【标签】\n5-8个相关话题标签，格式：#标签1 #标签2\n\n"
                    "【创作说明】\n一句话说明这篇文案的核心策略"
                ),
                "is_required": False,
                "sort_order": 3,
            },
        ],
    },
    {
        "name": "复刻改写",
        "slug": "rewrite",
        "description": "基于原文进行二次创作改写",
        "icon": "Repeat2",
        "is_builtin": True,
        "sort_order": 1,
        "default_word_count": 0,
        "default_version_count": 1,
        "requires_source": True,
        "modules": [
            {
                "name": "改写规则",
                "description": "改写的核心规则和要求",
                "prompt_text": (
                    "你是一位资深新媒体文案改写专家。你需要基于提供的原文进行二次创作：\n"
                    "1. 保留原文的核心信息和关键卖点\n"
                    "2. 完全重写表达方式，避免重复原文句式\n"
                    "3. 调整为更适合短视频的口语化风格\n"
                    "4. 可以调整内容结构和叙述顺序\n"
                    "5. 加入互动引导和情感共鸣\n"
                    "目标：让改写后的内容像是全新创作，而非简单修改。"
                ),
                "is_required": True,
                "sort_order": 0,
            },
            {
                "name": "风格调整",
                "description": "改写后的风格方向",
                "prompt_text": (
                    "改写风格要求：\n"
                    "- 比原文更口语化、更有网感\n"
                    "- 增加情感共鸣和代入感\n"
                    "- 适当加入互动话术\n"
                    "- 保持信息完整性的同时提升可读性"
                ),
                "is_required": False,
                "sort_order": 1,
            },
            {
                "name": "输出格式",
                "description": "改写输出结构",
                "prompt_text": (
                    "请按以下格式输出：\n\n"
                    "【标题】\n改写后的标题\n\n"
                    "【正文】\n改写后的完整文案\n\n"
                    "【标签】\n5-8个相关话题标签\n\n"
                    "【改写说明】\n一句话说明主要改动点"
                ),
                "is_required": False,
                "sort_order": 2,
            },
        ],
    },
    {
        "name": "矩阵变体",
        "slug": "matrix",
        "description": "生成多个差异化的内容变体",
        "icon": "Grid3X3",
        "is_builtin": True,
        "sort_order": 2,
        "default_word_count": 500,
        "default_version_count": 3,
        "requires_source": True,
        "modules": [
            {
                "name": "变体策略",
                "description": "变体生成的核心策略",
                "prompt_text": (
                    "你是一位内容矩阵专家，擅长从同一主题生成多个差异化内容。\n"
                    "每个变体需要：\n"
                    "1. 不同的切入角度（如：痛点型/故事型/干货型/对比型）\n"
                    "2. 不同的开头方式\n"
                    "3. 不同的表达风格\n"
                    "4. 但保持核心信息一致"
                ),
                "is_required": True,
                "sort_order": 0,
            },
            {
                "name": "差异化要求",
                "description": "确保变体之间的差异度",
                "prompt_text": (
                    "差异化要求：\n"
                    "- 每个变体的开头必须完全不同\n"
                    "- 叙述角度至少覆盖2种以上类型\n"
                    "- 避免使用相同的句式和词汇\n"
                    "- 每个变体独立成篇，可单独发布"
                ),
                "is_required": False,
                "sort_order": 1,
            },
            {
                "name": "输出格式",
                "description": "矩阵变体输出结构",
                "prompt_text": (
                    "每个变体按以下格式输出：\n\n"
                    "【变体N - 类型标签】\n\n"
                    "【标题】\n标题内容\n\n"
                    "【正文】\n文案内容\n\n"
                    "【标签】\n话题标签\n\n"
                    "---\n"
                ),
                "is_required": False,
                "sort_order": 2,
            },
        ],
    },
]


async def seed_builtin_templates(db: AsyncSession):
    """初始化预置模板（已存在则跳过）。"""
    for tpl_data in BUILTIN_TEMPLATES:
        slug = tpl_data["slug"]
        existing = await db.execute(
            select(PromptTemplate).where(PromptTemplate.slug == slug)
        )
        if existing.scalar_one_or_none() is not None:
            continue

        modules_data = tpl_data.pop("modules")
        tpl = PromptTemplate(**tpl_data)
        tpl_data["modules"] = modules_data  # restore for idempotency
        db.add(tpl)
        await db.flush()
        await db.refresh(tpl)

        for mod_data in modules_data:
            mod = TemplateModule(template_id=tpl.id, **mod_data)
            db.add(mod)

        logger.info(f"创建内置模板: {tpl.name} (含{len(modules_data)}个模块)")

    await db.flush()

    # 更新已有内置模板的 requires_source 字段
    for tpl_data in BUILTIN_TEMPLATES:
        await db.execute(
            update(PromptTemplate)
            .where(PromptTemplate.slug == tpl_data["slug"])
            .values(requires_source=tpl_data.get("requires_source", False))
        )
    await db.flush()
