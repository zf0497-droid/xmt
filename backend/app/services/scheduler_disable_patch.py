"""
Scheduler任务禁用补丁

用途：临时禁用依赖LLM质量评估的定时任务

使用方法：
1. 在scheduler_service.py中导入此模块
2. 用DISABLED_JOB包装需要禁用的任务函数

示例：
    from app.services.scheduler_disable_patch import DISABLED_JOB

    @DISABLED_JOB("_author_demand_match_job", "Phase 1 LLM清理")
    async def _author_demand_match_job():
        ...
"""

import logging
from functools import wraps

logger = logging.getLogger(__name__)


def DISABLED_JOB(job_name: str, reason: str = ""):
    """装饰器：禁用定时任务并记录日志"""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            logger.info(
                f"[DISABLED] 任务 {job_name} 已被禁用。"
                f"原因: {reason or '维护中'}"
            )
            return None
        return wrapper
    return decorator


# 需要禁用的任务列表（用于文档记录）
DISABLED_JOBS = [
    {
        "name": "_author_demand_match_job",
        "reason": "依赖work_quality_service，Phase 1清理中",
        "location": "scheduler_service.py:1024"
    },
    {
        "name": "_periodic_refilter_job",
        "reason": "依赖work_quality_service，Phase 1清理中",
        "location": "scheduler_service.py:1114"
    }
]
