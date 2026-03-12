"""Multi-tier caching system for data optimization."""

import time
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

# In-memory cache (TTL: 30 seconds)
_memory_cache: dict[str, tuple[Any, float]] = {}


async def get_cached(key: str, ttl: int = 30) -> Optional[Any]:
    """Get cached data if not expired."""
    if key in _memory_cache:
        data, timestamp = _memory_cache[key]
        if time.time() - timestamp < ttl:
            logger.debug(f"Cache hit: {key}")
            return data
        else:
            del _memory_cache[key]
    return None


async def set_cached(key: str, data: Any):
    """Store data in memory cache."""
    _memory_cache[key] = (data, time.time())
    logger.debug(f"Cache set: {key}")


async def clear_cache(pattern: Optional[str] = None):
    """Clear cache entries matching pattern."""
    if pattern:
        keys_to_delete = [k for k in _memory_cache.keys() if pattern in k]
        for key in keys_to_delete:
            del _memory_cache[key]
        logger.info(f"Cleared {len(keys_to_delete)} cache entries matching '{pattern}'")
    else:
        _memory_cache.clear()
        logger.info("Cleared all cache entries")
