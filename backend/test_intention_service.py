"""测试意向配置API"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from app.services.intention_service import IntentionService
from app.database import AsyncSessionLocal
from app.models.comment import Comment
from app.models.video import Video

async def test_intention_service():
    """测试意向统计服务"""
    async with AsyncSessionLocal() as db:
        # 测试关键词匹配
        keywords = ["怎么买", "哪里买", "多少钱", "价格", "购买", "链接"]

        test_cases = [
            ("这个产品怎么买啊？", True),
            ("多少钱一瓶", True),
            ("求购买链接", True),
            ("这个颜色真好看", False),
            ("效果不错", False),
        ]

        print("=== 关键词匹配测试 ===")
        for text, expected in test_cases:
            result = IntentionService.match_intention_keywords(text, keywords)
            status = "✓" if result == expected else "✗"
            print(f"{status} '{text}' -> {result} (期望: {expected})")

        print("\n=== 意向率计算测试 ===")
        # 测试视频意向率计算
        from sqlalchemy import select, text
        result = await db.execute(
            text("SELECT id FROM videos LIMIT 1")
        )
        video = result.first()

        if video:
            video_id = video[0]
            intention_data = await IntentionService.calculate_video_intention_rate(db, video_id, "美妆")
            if intention_data:
                print(f"视频 {video_id} 意向率: {intention_data['intention_rate']}%")
                print(f"意向评论数: {intention_data['intention_count']}/{intention_data['total_count']}")
            else:
                print("未找到美妆行业配置")
        else:
            print("数据库中暂无视频数据")

if __name__ == "__main__":
    asyncio.run(test_intention_service())
