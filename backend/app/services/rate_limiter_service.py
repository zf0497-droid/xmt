"""API 限流保护服务 - 令牌桶算法 + 熔断器"""

import asyncio
import time
import logging
from enum import Enum
from collections import deque
from typing import Optional, Dict, Any
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class RateLimiter:
    """API 限流器 - 令牌桶算法"""

    def __init__(
        self,
        rate: int = 15,  # 每分钟令牌数（抖音安全阈值）
        burst: int = 3,  # 突发容量（不超过3个连续请求）
        time_window: int = 60  # 时间窗口（秒）
    ):
        """
        初始化限流器

        Args:
            rate: 每分钟生成的令牌数
            burst: 桶的最大容量（突发请求数）
            time_window: 时间窗口（秒）
        """
        self.rate = rate
        self.burst = burst
        self.time_window = time_window
        self.tokens = float(burst)  # 当前令牌数
        self.last_update = time.time()
        self.lock = asyncio.Lock()

        # 统计信息
        self.total_requests = 0
        self.allowed_requests = 0
        self.rejected_requests = 0
        self.wait_times: list[float] = []

        # 降级策略
        self.consecutive_failures = 0
        self.cooldown_until: Optional[float] = None

    async def acquire(self, tokens: int = 1, wait: bool = True) -> bool:
        """
        获取令牌

        Args:
            tokens: 需要的令牌数
            wait: 是否等待令牌可用

        Returns:
            是否成功获取令牌
        """
        async with self.lock:
            self.total_requests += 1

            # 检查是否在冷却期
            if self.cooldown_until and time.time() < self.cooldown_until:
                logger.warning(
                    f"[RateLimiter] In cooldown period until "
                    f"{datetime.fromtimestamp(self.cooldown_until).isoformat()}"
                )
                self.rejected_requests += 1
                return False

            # 补充令牌
            now = time.time()
            elapsed = now - self.last_update
            self.tokens = min(
                self.burst,
                self.tokens + (elapsed * self.rate / self.time_window)
            )
            self.last_update = now

            # 检查令牌是否足够
            if self.tokens >= tokens:
                self.tokens -= tokens
                self.allowed_requests += 1
                return True

            # 令牌不足
            if not wait:
                self.rejected_requests += 1
                logger.debug(f"[RateLimiter] Rejected: insufficient tokens ({self.tokens:.2f} < {tokens})")
                return False

            # 等待令牌补充
            wait_time = (tokens - self.tokens) * self.time_window / self.rate
            self.wait_times.append(wait_time)
            logger.debug(f"[RateLimiter] Waiting {wait_time:.2f}s for tokens")

        # 释放锁后等待
        await asyncio.sleep(wait_time)

        # 重新获取（不等待）
        return await self.acquire(tokens, wait=False)

    async def record_failure(self):
        """记录 API 调用失败，渐进式降速"""
        async with self.lock:
            self.consecutive_failures += 1

            if self.consecutive_failures >= 5:
                # 连续失败5次：长冷却（3分钟），大幅降速
                cooldown_duration = 180
                self.cooldown_until = time.time() + cooldown_duration
                self.rate = max(5, self.rate // 2)
                logger.warning(
                    f"[RateLimiter] 连续失败{self.consecutive_failures}次，"
                    f"冷却{cooldown_duration}秒，速率降至{self.rate}/分钟"
                )
            elif self.consecutive_failures >= 3:
                # 连续失败3次：短冷却（30秒），小幅降速
                cooldown_duration = 30
                self.cooldown_until = time.time() + cooldown_duration
                self.rate = max(8, int(self.rate * 0.7))
                logger.warning(
                    f"[RateLimiter] 连续失败{self.consecutive_failures}次，"
                    f"冷却{cooldown_duration}秒，速率降至{self.rate}/分钟"
                )

    async def record_success(self):
        """记录 API 调用成功，逐步恢复速率"""
        async with self.lock:
            self.consecutive_failures = 0
            self.cooldown_until = None
            # 成功时缓慢恢复速率（每次+2，最多恢复到初始值）
            if self.rate < 30:
                self.rate = min(30, self.rate + 2)

    def get_stats(self) -> Dict[str, Any]:
        """获取限流统计信息"""
        allowed_rate = (
            self.allowed_requests / self.total_requests * 100
            if self.total_requests > 0
            else 0
        )
        avg_wait_time = (
            sum(self.wait_times) / len(self.wait_times)
            if self.wait_times
            else 0
        )

        return {
            "rate_per_minute": self.rate,
            "burst_capacity": self.burst,
            "current_tokens": round(self.tokens, 2),
            "total_requests": self.total_requests,
            "allowed_requests": self.allowed_requests,
            "rejected_requests": self.rejected_requests,
            "allowed_rate": round(allowed_rate, 2),
            "avg_wait_time_seconds": round(avg_wait_time, 2),
            "consecutive_failures": self.consecutive_failures,
            "in_cooldown": self.cooldown_until is not None and time.time() < self.cooldown_until,
            "cooldown_until": (
                datetime.fromtimestamp(self.cooldown_until).isoformat()
                if self.cooldown_until and time.time() < self.cooldown_until
                else None
            )
        }

    def reset_stats(self):
        """重置统计信息"""
        self.total_requests = 0
        self.allowed_requests = 0
        self.rejected_requests = 0
        self.wait_times = []


class AdaptiveRateLimiter(RateLimiter):
    """自适应限流器 - 根据 API 响应时间动态调整"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.response_times: list[float] = []
        self.max_response_time = 5.0  # 最大响应时间（秒）
        self.min_rate = 20  # 最小速率
        self.max_rate = 200  # 最大速率
        self.initial_rate = self.rate

    async def record_response_time(self, response_time: float):
        """记录 API 响应时间并动态调整速率"""
        async with self.lock:
            self.response_times.append(response_time)

            # 保留最近 100 个响应时间
            if len(self.response_times) > 100:
                self.response_times = self.response_times[-100:]

            # 计算平均响应时间
            avg_response_time = sum(self.response_times) / len(self.response_times)

            # 动态调整速率
            if avg_response_time > self.max_response_time:
                # 响应慢，降低速率
                new_rate = max(self.min_rate, self.rate * 0.8)
                if new_rate != self.rate:
                    logger.info(
                        f"[AdaptiveRateLimiter] Reducing rate: {self.rate} -> {new_rate} "
                        f"(avg_response_time={avg_response_time:.2f}s)"
                    )
                    self.rate = int(new_rate)
            elif avg_response_time < self.max_response_time * 0.5:
                # 响应快，提高速率
                new_rate = min(self.max_rate, self.rate * 1.2)
                if new_rate != self.rate:
                    logger.info(
                        f"[AdaptiveRateLimiter] Increasing rate: {self.rate} -> {new_rate} "
                        f"(avg_response_time={avg_response_time:.2f}s)"
                    )
                    self.rate = int(new_rate)


# ---------------------------------------------------------------------------
# 熔断器 - 三态：CLOSED → OPEN → HALF_OPEN → CLOSED
# ---------------------------------------------------------------------------

class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """三态熔断器，防止被反爬封禁后继续发请求加深封禁。

    状态转换：
    - CLOSED→OPEN：滑动窗口内失败率>80%（50次窗口），或连续失败10次
    - OPEN：拒绝所有请求，持续 open_duration 秒（翻倍递增，最长30分钟）
    - OPEN→HALF_OPEN：熔断时间到期，放行试探请求
    - HALF_OPEN→CLOSED：连续3次试探成功
    - HALF_OPEN→OPEN：试探失败，重新熔断（时长翻倍）
    """

    def __init__(
        self,
        window_size: int = 50,
        failure_threshold: float = 0.8,
        consecutive_failure_limit: int = 10,
        base_open_duration: float = 300,  # 5 minutes
        max_open_duration: float = 1800,  # 30 minutes
        recovery_successes: int = 3,
    ):
        self.window_size = window_size
        self.failure_threshold = failure_threshold
        self.consecutive_failure_limit = consecutive_failure_limit
        self.base_open_duration = base_open_duration
        self.max_open_duration = max_open_duration
        self.recovery_successes = recovery_successes

        self.state = CircuitState.CLOSED
        self._results: deque = deque(maxlen=window_size)  # True=success, False=failure
        self._consecutive_failures = 0
        self._consecutive_probe_successes = 0
        self._open_until: float = 0
        self._current_open_duration = base_open_duration
        self._lock = asyncio.Lock()

    def can_proceed(self) -> bool:
        """检查是否可以发送请求。非 async 版本用于快速检查。"""
        if self.state == CircuitState.CLOSED:
            return True
        if self.state == CircuitState.OPEN:
            if time.time() >= self._open_until:
                self.state = CircuitState.HALF_OPEN
                self._consecutive_probe_successes = 0
                logger.info("[CircuitBreaker] OPEN → HALF_OPEN，开始试探")
                return True
            return False
        # HALF_OPEN: 允许试探请求
        return True

    async def record_success(self):
        """记录请求成功。"""
        async with self._lock:
            self._results.append(True)
            self._consecutive_failures = 0

            if self.state == CircuitState.HALF_OPEN:
                self._consecutive_probe_successes += 1
                if self._consecutive_probe_successes >= self.recovery_successes:
                    self.state = CircuitState.CLOSED
                    self._current_open_duration = self.base_open_duration
                    logger.info("[CircuitBreaker] HALF_OPEN → CLOSED，恢复正常")

    async def record_failure(self):
        """记录请求失败（仅 ANTI_CRAWL / RATE_LIMITED 类型应调用）。"""
        async with self._lock:
            self._results.append(False)
            self._consecutive_failures += 1

            if self.state == CircuitState.HALF_OPEN:
                # 试探失败，重新熔断（时长翻倍）
                self._current_open_duration = min(
                    self._current_open_duration * 2, self.max_open_duration
                )
                self._open_circuit()
                return

            if self.state == CircuitState.CLOSED:
                # 连续失败触发
                if self._consecutive_failures >= self.consecutive_failure_limit:
                    self._open_circuit()
                    return
                # 窗口失败率触发
                if len(self._results) >= self.window_size:
                    fail_count = sum(1 for r in self._results if not r)
                    if fail_count / len(self._results) >= self.failure_threshold:
                        self._open_circuit()

    def _open_circuit(self):
        """进入 OPEN 状态。"""
        self.state = CircuitState.OPEN
        self._open_until = time.time() + self._current_open_duration
        self._consecutive_probe_successes = 0
        logger.warning(
            f"[CircuitBreaker] → OPEN，熔断 {self._current_open_duration:.0f} 秒"
            f"（连续失败 {self._consecutive_failures} 次）"
        )

    def get_failure_rate(self) -> float:
        """返回当前窗口的失败率。"""
        if not self._results:
            return 0.0
        fail_count = sum(1 for r in self._results if not r)
        return fail_count / len(self._results)

    def get_status(self) -> Dict[str, Any]:
        """返回熔断器状态信息。"""
        remaining = 0.0
        if self.state == CircuitState.OPEN:
            remaining = max(0, self._open_until - time.time())
        return {
            "state": self.state.value,
            "failure_rate": round(self.get_failure_rate(), 3),
            "consecutive_failures": self._consecutive_failures,
            "window_size": len(self._results),
            "open_duration_seconds": self._current_open_duration,
            "remaining_cooldown_seconds": round(remaining, 1),
            "probe_successes": self._consecutive_probe_successes,
        }


# 全局熔断器实例
_circuit_breaker: Optional[CircuitBreaker] = None


def get_circuit_breaker() -> CircuitBreaker:
    """获取全局熔断器实例。"""
    global _circuit_breaker
    if _circuit_breaker is None:
        _circuit_breaker = CircuitBreaker()
    return _circuit_breaker


# 全局限流器实例
_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter(
    rate: int = 30,
    burst: int = 5,
    adaptive: bool = False
) -> RateLimiter:
    """获取全局限流器实例"""
    global _rate_limiter
    if _rate_limiter is None:
        if adaptive:
            _rate_limiter = AdaptiveRateLimiter(rate=rate, burst=burst)
        else:
            _rate_limiter = RateLimiter(rate=rate, burst=burst)
    return _rate_limiter


# 装饰器：为函数添加限流
def rate_limited(tokens: int = 1, wait: bool = True):
    """
    限流装饰器

    Args:
        tokens: 需要的令牌数
        wait: 是否等待令牌可用
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            limiter = get_rate_limiter()
            if not await limiter.acquire(tokens=tokens, wait=wait):
                raise Exception("Rate limit exceeded")
            return await func(*args, **kwargs)
        return wrapper
    return decorator


class BatchLimiter:
    """批次限流器 — 控制单批次请求总量和批次间隔。

    每个批次最多 batch_limit 次请求，用完后必须等待 batch_interval_hours 小时。
    """

    def __init__(self):
        self._count = 0
        self._batch_start: Optional[float] = None
        self._lock = asyncio.Lock()

    def _get_config(self):
        from app.config import settings
        return settings.request_batch_limit, settings.request_batch_interval_hours

    async def acquire(self) -> bool:
        """尝试获取一次请求配额。返回True=允许，False=批次已满需等待。"""
        async with self._lock:
            batch_limit, interval_hours = self._get_config()
            now = time.time()

            # 首次请求或间隔已过，重置批次
            if self._batch_start is None or (now - self._batch_start) >= interval_hours * 3600:
                self._count = 0
                self._batch_start = now

            if self._count >= batch_limit:
                return False

            self._count += 1
            return True

    def remaining(self) -> dict:
        """返回当前批次状态。"""
        batch_limit, interval_hours = self._get_config()
        now = time.time()
        if self._batch_start is None:
            return {"used": 0, "limit": batch_limit, "next_reset": None}

        elapsed = now - self._batch_start
        interval_sec = interval_hours * 3600
        if elapsed >= interval_sec:
            return {"used": 0, "limit": batch_limit, "next_reset": None}

        remaining_sec = interval_sec - elapsed
        return {
            "used": self._count,
            "limit": batch_limit,
            "next_reset_seconds": int(remaining_sec),
        }


_batch_limiter: Optional[BatchLimiter] = None


def get_batch_limiter() -> BatchLimiter:
    """获取全局批次限流器实例。"""
    global _batch_limiter
    if _batch_limiter is None:
        _batch_limiter = BatchLimiter()
    return _batch_limiter
