"""
意向配置API
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional
from app.database import get_db
from app.models.intention_config import IntentionConfig
from pydantic import BaseModel

router = APIRouter(prefix="/api/intention-configs", tags=["intention-config"])


class IntentionConfigCreate(BaseModel):
    industry: str
    intention_keywords: List[str]
    is_active: bool = True
    description: Optional[str] = ""


class IntentionConfigUpdate(BaseModel):
    intention_keywords: Optional[List[str]] = None
    is_active: Optional[bool] = None
    description: Optional[str] = None


@router.get("")
async def get_intention_configs(db: AsyncSession = Depends(get_db)):
    """获取所有意向配置"""
    result = await db.execute(select(IntentionConfig))
    configs = result.scalars().all()
    return [
        {
            "id": c.id,
            "industry": c.industry,
            "intention_keywords": c.get_keywords_list(),
            "is_active": c.is_active,
            "description": c.description if c.description else None
        } for c in configs
    ]


@router.post("")
async def create_intention_config(config: IntentionConfigCreate, db: AsyncSession = Depends(get_db)):
    """创建意向配置"""
    result = await db.execute(select(IntentionConfig).filter(IntentionConfig.industry == config.industry))
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="该行业配置已存在")

    new_config = IntentionConfig(
        industry=config.industry,
        is_active=config.is_active,
        description=config.description or ""
    )
    new_config.set_keywords_list(config.intention_keywords)

    db.add(new_config)
    await db.commit()
    await db.refresh(new_config)

    return {
        "id": new_config.id,
        "industry": new_config.industry,
        "intention_keywords": new_config.get_keywords_list(),
        "is_active": new_config.is_active,
        "description": new_config.description
    }


@router.put("/{config_id}")
async def update_intention_config(config_id: int, config: IntentionConfigUpdate, db: AsyncSession = Depends(get_db)):
    """更新意向配置"""
    result = await db.execute(select(IntentionConfig).filter(IntentionConfig.id == config_id))
    db_config = result.scalar_one_or_none()
    if not db_config:
        raise HTTPException(status_code=404, detail="配置不存在")

    if config.intention_keywords is not None:
        db_config.set_keywords_list(config.intention_keywords)
    if config.is_active is not None:
        db_config.is_active = config.is_active
    if config.description is not None:
        db_config.description = config.description

    await db.commit()
    await db.refresh(db_config)

    return {
        "id": db_config.id,
        "industry": db_config.industry,
        "intention_keywords": db_config.get_keywords_list(),
        "is_active": db_config.is_active,
        "description": db_config.description
    }


@router.delete("/{config_id}")
async def delete_intention_config(config_id: int, db: AsyncSession = Depends(get_db)):
    """删除意向配置"""
    result = await db.execute(select(IntentionConfig).filter(IntentionConfig.id == config_id))
    db_config = result.scalar_one_or_none()
    if not db_config:
        raise HTTPException(status_code=404, detail="配置不存在")

    await db.delete(db_config)
    await db.commit()

    return {"message": "删除成功"}
