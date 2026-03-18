"""提示词模块服务 — CRUD、种子数据、prompt拼装。"""

import json
import logging
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.prompt_module import PromptModule

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════
# CRUD
# ══════════════════════════════════════════════════════

async def get_modules(db: AsyncSession, active_only: bool = False):
    """获取所有模块，按sort_order排序。"""
    q = select(PromptModule).order_by(PromptModule.sort_order, PromptModule.id)
    if active_only:
        q = q.where(PromptModule.is_active == True)
    result = await db.execute(q)
    return result.scalars().all()


async def get_module(db: AsyncSession, module_id: int):
    """获取单个模块。"""
    result = await db.execute(select(PromptModule).where(PromptModule.id == module_id))
    return result.scalar_one_or_none()


async def create_module(db: AsyncSession, data: dict) -> PromptModule:
    """创建模块。"""
    module = PromptModule(**data)
    db.add(module)
    await db.flush()
    await db.refresh(module)
    return module


async def update_module(db: AsyncSession, module_id: int, data: dict) -> Optional[PromptModule]:
    """更新模块。"""
    module = await get_module(db, module_id)
    if not module:
        return None
    for k, v in data.items():
        if hasattr(module, k):
            setattr(module, k, v)
    await db.flush()
    await db.refresh(module)
    return module


async def delete_module(db: AsyncSession, module_id: int) -> bool:
    """删除模块（内置模块不可删）。"""
    module = await get_module(db, module_id)
    if not module:
        return False
    if module.is_builtin:
        raise ValueError("内置模块不可删除")
    await db.delete(module)
    await db.flush()
    return True


async def reorder_modules(db: AsyncSession, id_order_list: list[int]):
    """批量更新排序。id_order_list是按新顺序排列的模块ID列表。"""
    for idx, mid in enumerate(id_order_list):
        await db.execute(
            update(PromptModule).where(PromptModule.id == mid).values(sort_order=idx)
        )
    await db.flush()


# ══════════════════════════════════════════════════════
# Prompt拼装
# ══════════════════════════════════════════════════════

async def assemble_prompt(
    db: AsyncSession,
    module_ids: list[int],
    topic: Optional[str] = None,
    source_text: Optional[str] = None,
    custom_instruction: Optional[str] = None,
) -> tuple[str, str, str]:
    """将选中模块拼装为完整的system_prompt和user_prompt。

    返回: (system_prompt, user_prompt, snapshot_json)
    """
    # 按module_ids顺序加载模块
    result = await db.execute(select(PromptModule).where(PromptModule.id.in_(module_ids)))
    modules = {m.id: m for m in result.scalars().all()}

    # 按传入顺序排列
    ordered = [modules[mid] for mid in module_ids if mid in modules]

    # system部分：category=system的模块
    system_parts = []
    user_parts = []

    for m in ordered:
        if m.category == "system":
            system_parts.append(f"## {m.name}\n{m.prompt_text}")
        else:
            user_parts.append(f"## {m.name}\n{m.prompt_text}")

    system_prompt = "\n\n".join(system_parts) if system_parts else "你是一位资深新媒体文案专家。"

    # user_prompt组装
    user_prompt_parts = []
    if user_parts:
        user_prompt_parts.extend(user_parts)
    if topic:
        user_prompt_parts.append(f"## 创作主题\n{topic}")
    if source_text:
        user_prompt_parts.append(f"## 原文内容\n{source_text}")
    if custom_instruction:
        user_prompt_parts.append(f"## 额外要求\n{custom_instruction}")

    user_prompt = "\n\n".join(user_prompt_parts) if user_prompt_parts else "请根据以上设定生成文案。"

    # 快照记录
    snapshot = {
        "module_ids": module_ids,
        "modules": [{"id": m.id, "name": m.name, "slug": m.slug} for m in ordered],
        "topic": topic,
        "has_source_text": bool(source_text),
        "custom_instruction": custom_instruction,
    }

    return system_prompt, user_prompt, json.dumps(snapshot, ensure_ascii=False)


# ══════════════════════════════════════════════════════
# 种子数据
# ══════════════════════════════════════════════════════

BUILTIN_MODULES = [
    {
        "name": "角色设定",
        "slug": "role_setup",
        "category": "system",
        "description": "定义AI的角色身份和能力边界",
        "prompt_text": (
            "你是一位资深新媒体文案专家，精通短视频脚本、种草文案、品牌故事创作。\n"
            "你了解抖音、小红书等平台的内容规则和爆款逻辑。\n"
            "你的文案风格接地气、有网感，善于用口语化表达打动用户。"
        ),
        "is_builtin": True,
        "sort_order": 0,
    },
    {
        "name": "企业画像",
        "slug": "company_profile",
        "category": "user",
        "description": "企业基本信息、产品定位、核心卖点",
        "prompt_text": (
            "请根据以下企业信息来创作内容：\n"
            "- 企业名称：[填写]\n"
            "- 所属行业：[填写]\n"
            "- 核心产品/服务：[填写]\n"
            "- 核心卖点（3个）：[填写]\n"
            "- 品牌调性：[专业/亲和/高端/年轻/...]\n"
            "确保文案始终围绕企业核心卖点展开。"
        ),
        "is_builtin": True,
        "sort_order": 1,
    },
    {
        "name": "用户画像",
        "slug": "user_profile",
        "category": "user",
        "description": "目标用户特征、痛点、需求",
        "prompt_text": (
            "目标用户画像：\n"
            "- 年龄段：[填写]\n"
            "- 性别偏向：[填写]\n"
            "- 核心痛点：[填写]\n"
            "- 消费决策因素：[价格/品质/口碑/便利性/...]\n"
            "- 常用平台：[抖音/小红书/微信/...]\n"
            "文案需要直击用户痛点，用他们的语言说话。"
        ),
        "is_builtin": True,
        "sort_order": 2,
    },
    {
        "name": "爆款开头",
        "slug": "hook_opening",
        "category": "system",
        "description": "短视频爆款开头公式和技巧",
        "prompt_text": (
            "开头必须在前3秒抓住注意力，使用以下公式之一：\n"
            "1. 痛点直击：「你是不是也遇到过XXX？」\n"
            "2. 反常识：「99%的人都不知道XXX」\n"
            "3. 利益前置：「学会这招，XXX」\n"
            "4. 场景代入：「上次我XXX的时候...」\n"
            "5. 数据冲击：「XXX行业数据显示...」\n"
            "禁止使用平淡的自我介绍开头。"
        ),
        "is_builtin": True,
        "sort_order": 3,
    },
    {
        "name": "爆款结尾",
        "slug": "hook_ending",
        "category": "system",
        "description": "引导互动/转化的结尾公式",
        "prompt_text": (
            "结尾必须引导用户行动，使用以下方式之一：\n"
            "1. 互动引导：「你觉得呢？评论区告诉我」\n"
            "2. 收藏引导：「先收藏，用得上的时候不用找」\n"
            "3. 关注引导：「关注我，持续分享XXX干货」\n"
            "4. 转化引导：「想了解更多，点击主页联系方式」\n"
            "5. 悬念引导：「下期告诉你XXX，记得关注不迷路」\n"
            "结尾不超过2句话，简洁有力。"
        ),
        "is_builtin": True,
        "sort_order": 4,
    },
    {
        "name": "内容风格",
        "slug": "content_style",
        "category": "system",
        "description": "语气、用词、排版要求",
        "prompt_text": (
            "内容风格要求：\n"
            "- 语气：口语化、像朋友聊天，不要官方腔\n"
            "- 句式：短句为主，每句不超过20字\n"
            "- 用词：避免专业术语，用大白话\n"
            "- 节奏：重要信息前加停顿词（「注意」「重点来了」）\n"
            "- 禁止：不用「的」字过多的长句，不用书面语"
        ),
        "is_builtin": True,
        "sort_order": 5,
    },
    {
        "name": "二创指令",
        "slug": "recreate_instruction",
        "category": "system",
        "description": "基于原文改写的通用指令",
        "prompt_text": (
            "你需要基于提供的原文进行二次创作：\n"
            "1. 保留原文的核心信息和关键卖点\n"
            "2. 完全重写表达方式，避免重复原文句式\n"
            "3. 调整为更适合短视频的口语化风格\n"
            "4. 可以调整内容结构和叙述顺序\n"
            "5. 加入互动引导和情感共鸣\n"
            "目标：让改写后的内容像是全新创作，而非简单修改。"
        ),
        "is_builtin": True,
        "sort_order": 6,
    },
    {
        "name": "输出格式",
        "slug": "output_format",
        "category": "system",
        "description": "输出结构要求（标题/正文/标签等）",
        "prompt_text": (
            "请按以下格式输出：\n\n"
            "【标题】\n一个吸引眼球的标题，不超过20字\n\n"
            "【正文】\n完整的文案内容\n\n"
            "【标签】\n5-8个相关话题标签，格式：#标签1 #标签2\n\n"
            "【创作说明】\n一句话说明这篇文案的核心策略"
        ),
        "is_builtin": True,
        "sort_order": 7,
    },
]


async def seed_builtin_modules(db: AsyncSession):
    """插入预置模块（已存在则跳过）。"""
    for data in BUILTIN_MODULES:
        slug = data["slug"]
        existing = await db.execute(
            select(PromptModule).where(PromptModule.slug == slug)
        )
        if existing.scalar_one_or_none() is None:
            db.add(PromptModule(**data))
            logger.info(f"创建内置模块: {data['name']}")
    await db.flush()
