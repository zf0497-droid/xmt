#!/usr/bin/env python3
"""批量重试失败的author刷新任务"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app.database import AsyncSessionLocal
from app.models.author import Author
from app.core.arq_tasks import enqueue_author_refresh
from sqlalchemy import select


async def retry_failed_authors():
    """重试数据为0的authors"""
    async with AsyncSessionLocal() as db:
        # 查找需要重试的authors
        result = await db.execute(
            select(Author)
            .where(Author.search_discovered == True)
            .where((Author.follower_count == 0) | (Author.aweme_count == 0))
            .limit(50)
        )
        authors = result.scalars().all()

        if not authors:
            print("没有需要重试的authors")
            return

        print(f"找到 {len(authors)} 个需要重试的authors")

        # 批量触发刷新任务
        success_count = 0
        for author in authors:
            try:
                await enqueue_author_refresh(author.sec_uid)
                success_count += 1
                print(f"✓ 已触发: {author.nickname or author.sec_uid[:20]}")
            except Exception as e:
                print(f"✗ 失败: {author.sec_uid[:20]} - {e}")

        print(f"\n完成: {success_count}/{len(authors)} 个任务已触发")


if __name__ == "__main__":
    asyncio.run(retry_failed_authors())
