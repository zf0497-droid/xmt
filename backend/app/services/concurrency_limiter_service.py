"""并发控制服务 - 管理 API 调用并发"""

import asyncio
from typing import Optional, Callable, Any
import logging

logger = logging.getLogger(__name__)


class ConcurrencyLimiter:
    """并发限制器 - 使用信号量控制并发数"""

    def __init__(self, max_concurrent: int = 10):
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.max_concurrent = max_concurrent

    async def run(self, coro):
        """在并发限制下运行协程"""
        async with self.semaphore:
            return await coro


# 全局并发限制器
_limiter: Optional[ConcurrencyLimiter] = None


def get_limiter(max_concurrent: int = 5) -> ConcurrencyLimiter:
    """获取全局并发限制器"""
    global _limiter
    if _limiter is None:
        _limiter = ConcurrencyLimiter(max_concurrent)
    return _limiter


async def gather_with_concurrency(max_concurrent: int, *tasks):
    """并发执行任务，限制最大并发数"""
    limiter = get_limiter(max_concurrent)
    return await asyncio.gather(*[limiter.run(task) for task in tasks], return_exceptions=True)
