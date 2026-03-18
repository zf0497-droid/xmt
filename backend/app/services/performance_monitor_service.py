"""性能监控服务 - 收集系统性能基线数据

用于 Phase 0: 性能基线测试
收集 API 调用次数、响应时间、失败率等关键指标
"""

import logging
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, List
from collections import defaultdict
import json
from pathlib import Path

logger = logging.getLogger(__name__)


class PerformanceMonitor:
    """性能监控器 - 单例模式"""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self._initialized = True

        # API 调用统计
        self.api_calls: Dict[str, List[Dict]] = defaultdict(list)

        # 任务执行统计
        self.task_executions: List[Dict] = []

        # 队列统计
        self.queue_stats: List[Dict] = []

        # 博主监控统计
        self.author_checks: List[Dict] = []

        # 数据持久化路径
        self.data_dir = Path("data/performance_metrics")
        self.data_dir.mkdir(parents=True, exist_ok=True)

        logger.info("[PerformanceMonitor] 性能监控服务已初始化")

    def record_api_call(
        self,
        endpoint: str,
        method: str = "GET",
        duration_ms: float = 0,
        success: bool = True,
        error: Optional[str] = None,
        metadata: Optional[Dict] = None
    ):
        """记录 API 调用"""
        record = {
            "timestamp": datetime.now().isoformat(),
            "endpoint": endpoint,
            "method": method,
            "duration_ms": round(duration_ms, 2),
            "success": success,
            "error": error,
            "metadata": metadata or {}
        }

        self.api_calls[endpoint].append(record)

        # 每 100 次调用持久化一次
        if len(self.api_calls[endpoint]) % 100 == 0:
            self._persist_api_calls()

    def record_task_execution(
        self,
        task_name: str,
        duration_ms: float,
        success: bool = True,
        items_processed: int = 0,
        error: Optional[str] = None,
        metadata: Optional[Dict] = None
    ):
        """记录任务执行"""
        record = {
            "timestamp": datetime.now().isoformat(),
            "task_name": task_name,
            "duration_ms": round(duration_ms, 2),
            "success": success,
            "items_processed": items_processed,
            "error": error,
            "metadata": metadata or {}
        }

        self.task_executions.append(record)

        # 每 50 次执行持久化一次
        if len(self.task_executions) % 50 == 0:
            self._persist_task_executions()

    def record_queue_stats(
        self,
        queue_name: str,
        queue_length: int,
        pending_jobs: int = 0,
        active_jobs: int = 0,
        metadata: Optional[Dict] = None
    ):
        """记录队列统计"""
        record = {
            "timestamp": datetime.now().isoformat(),
            "queue_name": queue_name,
            "queue_length": queue_length,
            "pending_jobs": pending_jobs,
            "active_jobs": active_jobs,
            "metadata": metadata or {}
        }

        self.queue_stats.append(record)

        # 每 100 次记录持久化一次
        if len(self.queue_stats) % 100 == 0:
            self._persist_queue_stats()

    def record_author_check(
        self,
        author_sec_uid: str,
        author_nickname: str,
        check_interval_minutes: int,
        lifecycle_stage: str,
        videos_found: int = 0,
        new_videos: int = 0,
        api_calls_made: int = 0,
        duration_ms: float = 0,
        success: bool = True,
        error: Optional[str] = None
    ):
        """记录博主检查"""
        record = {
            "timestamp": datetime.now().isoformat(),
            "author_sec_uid": author_sec_uid,
            "author_nickname": author_nickname,
            "check_interval_minutes": check_interval_minutes,
            "lifecycle_stage": lifecycle_stage,
            "videos_found": videos_found,
            "new_videos": new_videos,
            "api_calls_made": api_calls_made,
            "duration_ms": round(duration_ms, 2),
            "success": success,
            "error": error
        }

        self.author_checks.append(record)

        # 每 50 次检查持久化一次
        if len(self.author_checks) % 50 == 0:
            self._persist_author_checks()

    def _persist_api_calls(self):
        """持久化 API 调用数据"""
        try:
            filename = self.data_dir / f"api_calls_{datetime.now().strftime('%Y%m%d')}.jsonl"
            with open(filename, "a", encoding="utf-8") as f:
                for endpoint, calls in self.api_calls.items():
                    for call in calls:
                        f.write(json.dumps(call, ensure_ascii=False) + "\n")

            # 清空内存中的数据
            self.api_calls.clear()

        except Exception as e:
            logger.error(f"[PerformanceMonitor] 持久化 API 调用数据失败: {e}")

    def _persist_task_executions(self):
        """持久化任务执行数据"""
        try:
            filename = self.data_dir / f"task_executions_{datetime.now().strftime('%Y%m%d')}.jsonl"
            with open(filename, "a", encoding="utf-8") as f:
                for record in self.task_executions:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")

            # 清空内存中的数据
            self.task_executions.clear()

        except Exception as e:
            logger.error(f"[PerformanceMonitor] 持久化任务执行数据失败: {e}")

    def _persist_queue_stats(self):
        """持久化队列统计数据"""
        try:
            filename = self.data_dir / f"queue_stats_{datetime.now().strftime('%Y%m%d')}.jsonl"
            with open(filename, "a", encoding="utf-8") as f:
                for record in self.queue_stats:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")

            # 清空内存中的数据
            self.queue_stats.clear()

        except Exception as e:
            logger.error(f"[PerformanceMonitor] 持久化队列统计数据失败: {e}")

    def _persist_author_checks(self):
        """持久化博主检查数据"""
        try:
            filename = self.data_dir / f"author_checks_{datetime.now().strftime('%Y%m%d')}.jsonl"
            with open(filename, "a", encoding="utf-8") as f:
                for record in self.author_checks:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")

            # 清空内存中的数据
            self.author_checks.clear()

        except Exception as e:
            logger.error(f"[PerformanceMonitor] 持久化博主检查数据失败: {e}")

    def flush_all(self):
        """强制持久化所有数据"""
        self._persist_api_calls()
        self._persist_task_executions()
        self._persist_queue_stats()
        self._persist_author_checks()
        logger.info("[PerformanceMonitor] 所有性能数据已持久化")

    def get_summary(self) -> Dict:
        """获取当前内存中的数据摘要"""
        # 统计 API 调用
        total_api_calls = sum(len(calls) for calls in self.api_calls.values())
        api_endpoints = list(self.api_calls.keys())

        return {
            "api_calls": {
                "total_records": total_api_calls,
                "total_endpoints": len(api_endpoints),
                "endpoints": api_endpoints
            },
            "task_executions": {
                "total_records": len(self.task_executions)
            },
            "queue_stats": {
                "total_records": len(self.queue_stats)
            },
            "author_checks": {
                "total_records": len(self.author_checks)
            },
            "data_dir": str(self.data_dir)
        }

    def get_summary_stats(self, hours: int = 24) -> Dict:
        """获取汇总统计（最近 N 小时）"""
        cutoff_time = datetime.now() - timedelta(hours=hours)

        # 读取最近的数据文件
        api_call_count = 0
        task_execution_count = 0
        author_check_count = 0

        # 简单统计（实际应该从文件读取）
        for endpoint, calls in self.api_calls.items():
            api_call_count += len(calls)

        task_execution_count = len(self.task_executions)
        author_check_count = len(self.author_checks)

        return {
            "period_hours": hours,
            "api_calls_total": api_call_count,
            "task_executions_total": task_execution_count,
            "author_checks_total": author_check_count,
            "data_dir": str(self.data_dir)
        }


# 全局单例
_monitor = PerformanceMonitor()


def get_performance_monitor() -> PerformanceMonitor:
    """获取性能监控器实例"""
    return _monitor


# 便捷函数
def record_api_call(*args, **kwargs):
    """记录 API 调用"""
    _monitor.record_api_call(*args, **kwargs)


def record_task_execution(*args, **kwargs):
    """记录任务执行"""
    _monitor.record_task_execution(*args, **kwargs)


def record_queue_stats(*args, **kwargs):
    """记录队列统计"""
    _monitor.record_queue_stats(*args, **kwargs)


def record_author_check(*args, **kwargs):
    """记录博主检查"""
    _monitor.record_author_check(*args, **kwargs)
