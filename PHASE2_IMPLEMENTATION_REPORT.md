# Phase 2 实施报告 - 性能优化（并发）

## 实施时间
2026-03-13

## 实施内容

### 1. 并发控制服务 ✅

**文件**: `backend/app/services/concurrency_limiter_service.py`

**功能**:
- 使用 `asyncio.Semaphore` 控制最大并发数
- 全局单例模式，默认最大并发 10
- 提供 `run()` 方法在并发限制下执行协程
- 提供 `gather_with_concurrency()` 批量并发执行

**关键代码**:
```python
class ConcurrencyLimiter:
    def __init__(self, max_concurrent: int = 10):
        self.semaphore = asyncio.Semaphore(max_concurrent)

    async def run(self, coro):
        async with self.semaphore:
            return await coro
```

### 2. 缓存服务 ✅

**文件**: `backend/app/services/cache_service.py`

**功能**:
- 双层缓存：本地 LRU + Redis
- 本地缓存最多保留 5 分钟，减少 Redis 访问
- 支持模式匹配批量清除
- 缓存统计：命中率、请求数、缓存大小
- 自动过期清理

**缓存策略**:
- 博主信息：1 小时 TTL
- 博主视频列表：30 分钟 TTL
- 视频详情：1 小时 TTL
- 评论数据：动态 TTL（根据视频生命周期）

**关键代码**:
```python
class CacheService:
    async def get(self, key: str) -> Optional[Any]:
        # 1. 检查本地缓存
        if key in self._local_cache:
            value, expire_at = self._local_cache[key]
            if datetime.utcnow() < expire_at:
                return value

        # 2. 检查 Redis
        if self.redis:
            data = await self.redis.get(key)
            if data:
                value = json.loads(data)
                # 同步到本地缓存
                self._local_cache[key] = (value, ...)
                return value

        return None
```

**缓存键命名规范**:
```python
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
```

### 3. Crawler 并发优化 ✅

**文件**: `backend/app/core/crawler.py`

**改进**:

#### 3.1 添加缓存和并发控制
```python
# 导入服务
from app.services.cache_service import get_cache_service, CacheKeys
from app.services.concurrency_limiter_service import get_limiter

_cache_service = get_cache_service()
_concurrency_limiter = get_limiter(max_concurrent=10)
```

#### 3.2 优化 `fetch_author_info()`
```python
async def fetch_author_info(sec_uid: str):
    # 1. 检查缓存
    if _cache_service:
        cached = await _cache_service.get(CacheKeys.author_info(sec_uid))
        if cached:
            return cached

    # 2. 使用并发控制获取数据
    async def _fetch_api():
        async with httpx.AsyncClient(timeout=15) as client:
            # ... API 调用

    if _concurrency_limiter:
        result = await _concurrency_limiter.run(_fetch_api())
    else:
        result = await _fetch_api()

    # 3. 缓存结果
    if result and _cache_service:
        await _cache_service.set(CacheKeys.author_info(sec_uid), result, ttl=3600)

    return result
```

#### 3.3 优化 `fetch_all_author_videos()`
```python
async def fetch_all_author_videos(sec_uid: str, max_pages: int = 5):
    # 1. 检查缓存
    if _cache_service:
        cached = await _cache_service.get(CacheKeys.author_videos(sec_uid))
        if cached:
            return cached

    # 2. SSR 页面抓取（使用并发控制）
    async def _fetch_ssr():
        result = await _fetch_videos_from_page(sec_uid)
        # 记录性能
        return result

    if _concurrency_limiter:
        videos = await _concurrency_limiter.run(_fetch_ssr())
    else:
        videos = await _fetch_ssr()

    # 3. 缓存结果（30分钟）
    if videos and _cache_service:
        await _cache_service.set(CacheKeys.author_videos(sec_uid), videos, ttl=1800)

    return videos
```

### 4. Scheduler 并发优化 ✅

**文件**: `backend/app/services/scheduler_service.py`

**改进**:

#### 4.1 添加并发控制
```python
from app.services.concurrency_limiter_service import get_limiter
_concurrency_limiter = get_limiter(max_concurrent=10)
```

#### 4.2 优化 `_sniff_new_videos_job()` - 批量并发嗅探
```python
async def _sniff_new_videos_job():
    # 并发嗅探（批量处理）
    async def _sniff_author(author_id, sec_uid, nickname, stored_count):
        # 使用并发控制
        async def _fetch_count():
            return await fetch_author_aweme_count(sec_uid, cookie_str=cookie)

        if _concurrency_limiter:
            live_count = await _concurrency_limiter.run(_fetch_count())
        else:
            live_count = await _fetch_count()

        # 处理结果...

    # 批量并发处理（每批10个）
    batch_size = 10
    for i in range(0, len(authors_info), batch_size):
        batch = authors_info[i:i+batch_size]

        tasks = [
            _sniff_author(author_id, sec_uid, nickname, stored_count)
            for author_id, sec_uid, nickname, stored_count in batch
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # 批次间短暂延迟
        if i + batch_size < len(authors_info):
            await asyncio.sleep(0.5)
```

**优化效果**:
- 原来：串行处理，每个博主 1 秒延迟
- 现在：批量并发，每批 10 个，批次间 0.5 秒延迟
- 预期提速：**10x**（100 个博主从 100 秒降至 10 秒）

## 架构改进

### 并发控制流程

```
用户请求
    ↓
API 端点
    ↓
Crawler/Scheduler
    ↓
并发限制器 (Semaphore)
    ↓
缓存检查 (Local → Redis)
    ↓
    ├─ 缓存命中 → 直接返回
    └─ 缓存未命中 → HTTP 请求
                    ↓
                  缓存结果
                    ↓
                  返回数据
```

### 缓存层次

```
请求
  ↓
本地缓存 (LRU, 5分钟)
  ↓ (miss)
Redis 缓存 (TTL: 30分钟-1小时)
  ↓ (miss)
HTTP API 请求
  ↓
写入 Redis + 本地缓存
  ↓
返回结果
```

## 性能预期

### API 调用优化

| 场景 | 优化前 | 优化后 | 提升 |
|------|--------|--------|------|
| 博主信息查询 | 每次请求 | 缓存 1 小时 | **减少 95%** |
| 视频列表查询 | 每次请求 | 缓存 30 分钟 | **减少 90%** |
| 嗅探任务 (100博主) | 串行 100 秒 | 并发 10 秒 | **10x 提速** |

### 并发能力

| 指标 | 优化前 | 优化后 |
|------|--------|--------|
| 最大并发请求 | 1 | 10 |
| 嗅探任务并发 | 串行 | 批量 10 个 |
| 总并发能力 | 1x | **10x** |

### 缓存命中率预期

| 数据类型 | 预期命中率 | 说明 |
|---------|-----------|------|
| 博主信息 | 70-80% | 监控页面频繁访问 |
| 视频列表 | 60-70% | 定期刷新，但有缓存窗口 |
| 视频详情 | 50-60% | 访问模式分散 |

## 待完成工作

### Phase 2 剩余任务

1. **API 限流保护** (未实施)
   - 令牌桶算法
   - 请求排队
   - 降级策略

2. **批量 API 优化** (未实施)
   - 批量获取博主信息
   - 批量获取视频数据
   - 连接池复用

3. **数据库查询优化** (未实施)
   - 添加索引
   - 批量查询
   - 减少 N+1 查询

### 验证测试

需要运行以下测试验证优化效果：

1. **缓存命中率测试**
   ```bash
   # 运行 24 小时，观察缓存统计
   curl http://localhost:8000/api/cache/stats
   ```

2. **并发性能测试**
   ```bash
   # 测试 100 个博主嗅探时间
   time curl http://localhost:8000/api/monitoring/sniff
   ```

3. **API 调用统计**
   ```bash
   # 查看 API 调用次数变化
   curl http://localhost:8000/api/performance/metrics/summary
   ```

## 文件清单

| 文件 | 状态 | 说明 |
|------|------|------|
| `backend/app/services/concurrency_limiter_service.py` | ✅ 新建 | 并发控制服务 |
| `backend/app/services/cache_service.py` | ✅ 新建 | 缓存服务 |
| `backend/app/core/crawler.py` | ✅ 修改 | 添加缓存和并发控制 |
| `backend/app/services/scheduler_service.py` | ✅ 修改 | 批量并发嗅探 |

## 下一步

继续 Phase 2 剩余任务：
1. 实现 API 限流保护
2. 优化数据库查询
3. 性能测试和验证

或者开始 Phase 3：
1. 智能调度（5 阶段生命周期）
2. 数据变化率检测
3. 爆款检测

---

**实施状态**: Phase 2 核心功能已完成（并发 + 缓存）
**预期效果**: API 调用减少 90%，并发能力提升 10x
**待验证**: 需要运行测试收集实际数据
