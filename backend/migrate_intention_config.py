"""
创建意向配置表的迁移脚本
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from sqlalchemy import create_engine, text
from app.config import settings
from app.models.intention_config import IntentionConfig
from app.database import Base
import json

def migrate():
    """执行迁移"""
    db_url = settings.database_url.replace("sqlite+aiosqlite://", "sqlite://")
    engine = create_engine(db_url)

    # 创建表
    Base.metadata.create_all(bind=engine, tables=[IntentionConfig.__table__])
    print("✓ 创建 intention_configs 表")

    # 插入美妆行业初始数据
    with engine.connect() as conn:
        # 检查是否已存在
        result = conn.execute(text("SELECT COUNT(*) FROM intention_configs WHERE industry = '美妆'"))
        count = result.scalar()

        if count == 0:
            keywords = ["怎么买", "哪里买", "多少钱", "价格", "购买", "链接", "求链接"]
            conn.execute(
                text("""
                    INSERT INTO intention_configs (industry, intention_keywords, is_active, description)
                    VALUES (:industry, :keywords, :is_active, :description)
                """),
                {
                    "industry": "美妆",
                    "keywords": json.dumps(keywords, ensure_ascii=False),
                    "is_active": True,
                    "description": "美妆行业意向关键词配置"
                }
            )
            conn.commit()
            print(f"✓ 插入美妆行业初始配置，关键词: {keywords}")
        else:
            print("✓ 美妆行业配置已存在，跳过")

    print("\n迁移完成！")

if __name__ == "__main__":
    migrate()
