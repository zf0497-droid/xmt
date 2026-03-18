"""增强的日志服务 - 统一日志格式和结构化日志

用于 Phase 1: 可观测性增强
提供统一的日志格式，便于追踪和分析
"""

import logging
import json
from datetime import datetime
from typing import Dict, Any, Optional
from enum import Enum


class LogAction(str, Enum):
    """日志动作类型"""
    MONITOR_START = "monitor_start"
    MONITOR_END = "monitor_end"
    AUTHOR_CHECK = "author_check"
    VIDEO_FETCH = "video_fetch"
    API_CALL = "api_call"
    TASK_ENQUEUE = "task_enqueue"
    TASK_EXECUTE = "task_execute"
    CACHE_HIT = "cache_hit"
    CACHE_MISS = "cache_miss"
    ERROR = "error"
    WARNING = "warning"


class LogResult(str, Enum):
    """日志结果类型"""
    SUCCESS = "success"
    FAILURE = "failure"
    PARTIAL = "partial"
    SKIPPED = "skipped"


class StructuredLogger:
    """结构化日志记录器"""

    def __init__(self, name: str):
        self.logger = logging.getLogger(name)

    def log_monitor_event(
        self,
        action: LogAction,
        result: LogResult,
        author_nickname: Optional[str] = None,
        author_sec_uid: Optional[str] = None,
        duration_ms: Optional[float] = None,
        details: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None
    ):
        """记录监控事件

        Args:
            action: 动作类型
            result: 结果类型
            author_nickname: 博主昵称
            author_sec_uid: 博主 sec_uid
            duration_ms: 执行时间（毫秒）
            details: 额外详情
            error: 错误信息
        """
        log_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "action": action.value,
            "result": result.value,
        }

        if author_nickname:
            log_data["author_nickname"] = author_nickname
        if author_sec_uid:
            log_data["author_sec_uid"] = author_sec_uid
        if duration_ms is not None:
            log_data["duration_ms"] = round(duration_ms, 2)
        if details:
            log_data["details"] = details
        if error:
            log_data["error"] = error

        # 格式化日志消息
        message = self._format_message(log_data)

        # 根据结果类型选择日志级别
        if result == LogResult.SUCCESS:
            self.logger.info(message)
        elif result == LogResult.FAILURE:
            self.logger.error(message)
        elif result == LogResult.PARTIAL:
            self.logger.warning(message)
        else:
            self.logger.info(message)

        # 同时输出 JSON 格式（便于机器解析）
        self.logger.debug(json.dumps(log_data, ensure_ascii=False))

    def _format_message(self, log_data: Dict[str, Any]) -> str:
        """格式化日志消息为人类可读格式"""
        parts = ["[Monitor]"]

        # 添加博主信息
        if "author_nickname" in log_data:
            parts.append(f"[Author: {log_data['author_nickname']}]")

        # 添加动作
        parts.append(f"[Action: {log_data['action']}]")

        # 添加结果
        result_emoji = {
            "success": "✓",
            "failure": "✗",
            "partial": "⚠",
            "skipped": "⊘"
        }
        emoji = result_emoji.get(log_data['result'], "•")
        parts.append(f"[Result: {emoji} {log_data['result']}]")

        # 添加执行时间
        if "duration_ms" in log_data:
            parts.append(f"[Duration: {log_data['duration_ms']}ms]")

        # 添加详情
        if "details" in log_data:
            details_str = ", ".join(f"{k}={v}" for k, v in log_data['details'].items())
            parts.append(f"[Details: {details_str}]")

        # 添加错误
        if "error" in log_data:
            parts.append(f"[Error: {log_data['error']}]")

        return " ".join(parts)

    def log_api_call(
        self,
        endpoint: str,
        method: str,
        duration_ms: float,
        success: bool,
        status_code: Optional[int] = None,
        error: Optional[str] = None
    ):
        """记录 API 调用"""
        self.log_monitor_event(
            action=LogAction.API_CALL,
            result=LogResult.SUCCESS if success else LogResult.FAILURE,
            duration_ms=duration_ms,
            details={
                "endpoint": endpoint,
                "method": method,
                "status_code": status_code
            },
            error=error
        )

    def log_author_check(
        self,
        author_nickname: str,
        author_sec_uid: str,
        interval_minutes: int,
        videos_found: int,
        new_videos: int,
        duration_ms: float,
        success: bool,
        error: Optional[str] = None
    ):
        """记录博主检查"""
        self.log_monitor_event(
            action=LogAction.AUTHOR_CHECK,
            result=LogResult.SUCCESS if success else LogResult.FAILURE,
            author_nickname=author_nickname,
            author_sec_uid=author_sec_uid,
            duration_ms=duration_ms,
            details={
                "interval_minutes": interval_minutes,
                "videos_found": videos_found,
                "new_videos": new_videos
            },
            error=error
        )

    def log_video_fetch(
        self,
        author_nickname: str,
        video_count: int,
        duration_ms: float,
        success: bool,
        strategy: Optional[str] = None,
        error: Optional[str] = None
    ):
        """记录视频获取"""
        self.log_monitor_event(
            action=LogAction.VIDEO_FETCH,
            result=LogResult.SUCCESS if success else LogResult.FAILURE,
            author_nickname=author_nickname,
            duration_ms=duration_ms,
            details={
                "video_count": video_count,
                "strategy": strategy
            },
            error=error
        )

    def log_cache_event(
        self,
        cache_key: str,
        hit: bool,
        ttl_seconds: Optional[int] = None
    ):
        """记录缓存事件"""
        self.log_monitor_event(
            action=LogAction.CACHE_HIT if hit else LogAction.CACHE_MISS,
            result=LogResult.SUCCESS,
            details={
                "cache_key": cache_key,
                "ttl_seconds": ttl_seconds
            }
        )


# 全局日志记录器实例
_loggers: Dict[str, StructuredLogger] = {}


def get_structured_logger(name: str) -> StructuredLogger:
    """获取结构化日志记录器

    Args:
        name: 日志记录器名称

    Returns:
        StructuredLogger 实例
    """
    if name not in _loggers:
        _loggers[name] = StructuredLogger(name)
    return _loggers[name]
