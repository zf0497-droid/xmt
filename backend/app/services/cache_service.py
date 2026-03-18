"""缓存服务 - 纯本地 LRU 缓存（无 Redis 依赖）"""

import re
import logging
from typing import Optional, Any, Dict
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class CacheService:
    """纯本地内存缓存，带 TTL"""

    def __init__(self, default_ttl: int = 3600):
        self.default_ttl = default_ttl
        self._local_cache: Dict[str, tuple[Any, datetime]] = {}
        self._cache_stats = {"hits": 0, "misses": 0}

    async def get(self, key: str) -> Optional[Any]:
        if key in self._local_cache:
            value, expire_at = self._local_cache[key]
            if datetime.utcnow() < expire_at:
                self._cache_stats["hits"] += 1
                return value
            else:
                del self._local_cache[key]

        self._cache_stats["misses"] += 1
        return None

    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        ttl = ttl or self.default_ttl
        expire_at = datetime.utcnow() + timedelta(seconds=ttl)
        self._local_cache[key] = (value, expire_at)
        return True

    async def delete(self, key: str) -> bool:
        self._local_cache.pop(key, None)
        return True

    async def clear_pattern(self, pattern: str) -> int:
        regex = re.compile("^" + pattern.replace("*", ".*") + "$")
        keys_to_delete = [k for k in self._local_cache if regex.match(k)]
        for key in keys_to_delete:
            del self._local_cache[key]
        return len(keys_to_delete)

    def get_stats(self) -> Dict[str, Any]:
        total = self._cache_stats["hits"] + self._cache_stats["misses"]
        hit_rate = (self._cache_stats["hits"] / total * 100) if total > 0 else 0
        return {
            "total_requests": total,
            "hits": self._cache_stats["hits"],
            "misses": self._cache_stats["misses"],
            "hit_rate": round(hit_rate, 2),
            "local_cache_size": len(self._local_cache),
        }

    async def cleanup_expired(self):
        now = datetime.utcnow()
        expired = [k for k, (_, exp) in self._local_cache.items() if now >= exp]
        for key in expired:
            del self._local_cache[key]


# 全局缓存服务实例
_cache_service: Optional[CacheService] = None


def get_cache_service(**kwargs) -> CacheService:
    global _cache_service
    if _cache_service is None:
        _cache_service = CacheService()
    return _cache_service


# 缓存键生成器
class CacheKeys:
    @staticmethod
    def author_info(sec_uid: str) -> str:
        return f"author:info:{sec_uid}"

    @staticmethod
    def author_videos(sec_uid: str, max_cursor: int = 0) -> str:
        return f"author:videos:{sec_uid}:{max_cursor}"

    @staticmethod
    def video_detail(aweme_id: str) -> str:
        return f"video:detail:{aweme_id}"

    @staticmethod
    def video_comments(aweme_id: str, cursor: int = 0) -> str:
        return f"video:comments:{aweme_id}:{cursor}"


class CacheTTL:
    AUTHOR_INFO_DEFAULT = 3600
    VIDEO_ULTRA_NEW = 300
    VIDEO_NEW = 1800
    VIDEO_GROWTH = 3600
    VIDEO_STABLE = 7200
    VIDEO_COLD = 86400
    COMMENTS_ULTRA_NEW = 600
    COMMENTS_NEW = 1800
    COMMENTS_GROWTH = 7200
    COMMENTS_STABLE = 21600
    COMMENTS_COLD = 86400

    @staticmethod
    def get_video_ttl(hours_since_publish: float) -> int:
        if hours_since_publish < 6:
            return CacheTTL.VIDEO_ULTRA_NEW
        elif hours_since_publish < 24:
            return CacheTTL.VIDEO_NEW
        elif hours_since_publish < 72:
            return CacheTTL.VIDEO_GROWTH
        elif hours_since_publish < 168:
            return CacheTTL.VIDEO_STABLE
        else:
            return CacheTTL.VIDEO_COLD

    @staticmethod
    def get_comments_ttl(hours_since_publish: float) -> int:
        if hours_since_publish < 6:
            return CacheTTL.COMMENTS_ULTRA_NEW
        elif hours_since_publish < 24:
            return CacheTTL.COMMENTS_NEW
        elif hours_since_publish < 72:
            return CacheTTL.COMMENTS_GROWTH
        elif hours_since_publish < 168:
            return CacheTTL.COMMENTS_STABLE
        else:
            return CacheTTL.COMMENTS_COLD
