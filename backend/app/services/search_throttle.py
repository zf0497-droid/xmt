"""Global search throttle — shared by manual search (API) and scheduled keyword search.

Design goals:
  1. Pool of 3 Playwright instances for concurrent searches
  2. Round-robin allocation with independent rate limiting per instance
  3. Manual search gets priority (timeout=0 → instant reject)
  4. Scheduled search waits up to `timeout` seconds for an instance
  5. Adaptive cooldown: shrinks on consecutive success, grows on failure/captcha
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

logger = logging.getLogger(__name__)

_BASE_COOLDOWN = 5.0
_MIN_COOLDOWN = 3.0
_MAX_COOLDOWN = 20.0
_SHRINK_FACTOR = 0.8
_SHRINK_AFTER_N_OK = 1
_POOL_SIZE = 3


@dataclass
class _InstanceState:
    """State for a single Playwright instance."""
    lock: asyncio.Lock
    last_finish: float = 0.0
    cooldown: float = _BASE_COOLDOWN
    consecutive_ok: int = 0
    current_keyword: str = ""


class _SearchThrottle:
    def __init__(self):
        self._instances: list[_InstanceState] = []
        self._next_instance: int = 0
        self._pool_lock: asyncio.Lock | None = None

    def _ensure_pool(self):
        if not self._instances:
            self._instances = [
                _InstanceState(lock=asyncio.Lock()) for _ in range(_POOL_SIZE)
            ]
            self._pool_lock = asyncio.Lock()

    def _get_instance_remaining(self, instance: _InstanceState) -> float:
        elapsed = time.time() - instance.last_finish
        return max(0.0, instance.cooldown - elapsed)

    @property
    def remaining(self) -> float:
        self._ensure_pool()
        return min(self._get_instance_remaining(inst) for inst in self._instances)

    @property
    def cooldown(self) -> float:
        self._ensure_pool()
        return sum(inst.cooldown for inst in self._instances) / len(self._instances)

    @property
    def is_busy(self) -> bool:
        self._ensure_pool()
        return all(inst.lock.locked() for inst in self._instances)

    @property
    def current_keyword(self) -> str:
        self._ensure_pool()
        keywords = [inst.current_keyword for inst in self._instances if inst.current_keyword]
        return ", ".join(keywords) if keywords else ""

    async def acquire(self, *, manual: bool = False, timeout: float | None = None) -> int | None:
        """Try to acquire a search slot from the pool.

        Args:
            manual: True for user-initiated search (instant reject if all busy)
            timeout: Max seconds to wait. None = wait forever, 0 = non-blocking.

        Returns instance index if acquired, None if timed out / rejected.
        """
        self._ensure_pool()

        async with self._pool_lock:
            start_idx = self._next_instance
            for offset in range(_POOL_SIZE):
                idx = (start_idx + offset) % _POOL_SIZE
                instance = self._instances[idx]
                remaining = self._get_instance_remaining(instance)

                if manual and remaining > 0:
                    continue

                if not manual and remaining > 0:
                    if timeout is not None and remaining > timeout:
                        continue
                    logger.info(f"[Throttle] Instance {idx}: waiting {remaining:.0f}s cooldown")
                    await asyncio.sleep(remaining)

                if timeout == 0:
                    if instance.lock.locked():
                        continue
                    try:
                        await asyncio.wait_for(instance.lock.acquire(), timeout=0.05)
                        self._next_instance = (idx + 1) % _POOL_SIZE
                        return idx
                    except (asyncio.TimeoutError, Exception):
                        continue

                try:
                    if timeout is not None:
                        await asyncio.wait_for(instance.lock.acquire(), timeout=timeout)
                    else:
                        await instance.lock.acquire()
                    self._next_instance = (idx + 1) % _POOL_SIZE
                    return idx
                except asyncio.TimeoutError:
                    continue

            return None

    def mark_start(self, instance_idx: int, keyword: str = ""):
        self._ensure_pool()
        self._instances[instance_idx].current_keyword = keyword

    def release(self, instance_idx: int, *, success: bool = True):
        """Release the search slot and update adaptive cooldown."""
        self._ensure_pool()
        instance = self._instances[instance_idx]
        instance.current_keyword = ""
        instance.last_finish = time.time()

        if success:
            instance.consecutive_ok += 1
            if instance.consecutive_ok >= _SHRINK_AFTER_N_OK:
                old = instance.cooldown
                instance.cooldown = max(_MIN_COOLDOWN, instance.cooldown * _SHRINK_FACTOR)
                if instance.cooldown < old:
                    logger.info(
                        f"[Throttle] Instance {instance_idx}: cooldown shrunk: {old:.0f}s → {instance.cooldown:.0f}s "
                        f"(consecutive_ok={instance.consecutive_ok})"
                    )
        else:
            instance.consecutive_ok = 0
            old = instance.cooldown
            instance.cooldown = min(_MAX_COOLDOWN, instance.cooldown * 1.2)
            logger.warning(
                f"[Throttle] Instance {instance_idx}: cooldown grew: {old:.0f}s → {instance.cooldown:.0f}s (failure)"
            )

        try:
            instance.lock.release()
        except RuntimeError:
            pass

    def force_reset(self):
        """Force-release all stuck locks by recreating instances."""
        self._instances = [
            _InstanceState(lock=asyncio.Lock()) for _ in range(_POOL_SIZE)
        ]
        self._next_instance = 0
        logger.warning("[Throttle] Force reset all instances")

    def status(self) -> dict:
        self._ensure_pool()
        return {
            "remaining": round(self.remaining, 1),
            "cooldown": round(self.cooldown, 1),
            "is_busy": self.is_busy,
            "current_keyword": self.current_keyword,
            "pool_size": _POOL_SIZE,
            "instances": [
                {
                    "locked": inst.lock.locked(),
                    "remaining": round(self._get_instance_remaining(inst), 1),
                    "cooldown": round(inst.cooldown, 1),
                    "keyword": inst.current_keyword,
                    "consecutive_ok": inst.consecutive_ok,
                }
                for inst in self._instances
            ],
        }


throttle = _SearchThrottle()
