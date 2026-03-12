"""验证意向配置数据"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from app.database import AsyncSessionLocal
from app.models.intention_config import IntentionConfig
from sqlalchemy import select

async def verify():
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(IntentionConfig))
        configs = result.scalars().all()

        if not configs:
            print("未找到任何配置")
            return

        for config in configs:
            print(f'ID: {config.id}')
            print(f'行业: {config.industry}')
            print(f'关键词: {config.get_keywords_list()}')
            print(f'启用状态: {config.is_active}')
            print(f'描述: {config.description}')
            print('---')

if __name__ == "__main__":
    asyncio.run(verify())
