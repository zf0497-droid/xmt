# 抖音监控系统 - 跨平台任务队列架构

## 架构选型：ARQ (Async Redis Queue)

### 为什么选择ARQ？

经过深入调研和对比分析，我们选择ARQ作为系统的任务队列基座：

#### 1. **真正的跨平台支持** ✅
- **Windows**: 完全支持，无需WSL
- **macOS**: 原生支持，无fork问题
- **Linux**: 生产环境首选

**对比其他方案：**
- ❌ **RQ**: [不支持Windows](https://stackoverflow.com/questions/79326079/rq-worker-error-on-windows-attributeerror-module-os-has-no-attribute-fork)（依赖os.fork），macOS上与asyncio有兼容性问题
- ❌ **Celery**: [从4.0版本开始不再官方支持Windows](https://celery.school/celery-on-windows)，需要WSL或eventlet workaround

#### 2. **与FastAPI完美集成** 🚀
- 基于asyncio/await，与FastAPI异步架构无缝配合
- 不需要同步/异步转换，代码更简洁
- [专为现代Python异步应用设计](https://www.bithost.in/blog/tech-3/how-to-run-fastapi-background-tasks-arq-vs-celery-11)

#### 3. **性能优异** ⚡
根据[官方文档](https://arq-docs.helpmanual.io/)和[性能测试](https://stevenyue.com/blogs/exploring-python-task-queue-libraries-with-load-test)：
- 比RQ快7倍（短任务无IO场景）
- 比Celery快2-3倍
- 低延迟：适合实时数据刷新

#### 4. **简单可靠** 📦
- API简洁，学习曲线平缓
- 内置重试机制
- 支持任务优先级、延迟执行、定时任务

#### 5. **自动启动** 🔄
- **无需手动启动Worker**
- ARQ Worker随FastAPI自动启动和停止
- 用户只需启动FastAPI，任务队列自动就绪

---

## 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                FastAPI Application (启动即可)                │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐            │
│  │  搜索API   │  │  监控API   │  │  手动刷新  │            │
│  └─────┬──────┘  └─────┬──────┘  └─────┬──────┘            │
│        │                │                │                    │
│        └────────────────┴────────────────┘                    │
│                         │                                     │
│                    ARQ Pool                                   │
│                  (enqueue_job)                                │
│                         │                                     │
│                    ARQ Worker                                 │
│                 (自动启动/后台运行)                           │
└─────────────────────┬───────────────────────────────────────┘
                      │
                      ▼
              ┌──────────────┐
              │  Redis Queue │
              └──────┬───────┘
                     │
                     ▼
            ┌──────────────┐
            │   Database   │
            │   (SQLite)   │
            └──────────────┘
```

---

## 使用方法

### 启动系统（Worker自动启动）

**只需启动FastAPI，ARQ Worker会自动启动：**

```bash
# 开发环境
uvicorn app.main:app --reload

# 生产环境
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

**日志会显示：**
```
[INFO] app.main: ARQ task queue initialized
[INFO] app.main: Starting ARQ worker...
[INFO] app.main: ARQ worker started in background
[INFO] arq.worker: Starting worker for 3 functions: refresh_author_info_task, refresh_video_stats_task, batch_refresh_authors_task
[INFO] arq.worker: redis_version=8.0.1 mem_usage=3.14M clients_connected=18 db_keys=428
```

✅ **无需任何额外操作，系统已就绪！**

---

## 任务类型

### 1. **实时数据刷新** (高优先级)
- `refresh_author_info_task`: 刷新作者完整信息
- `refresh_video_stats_task`: 刷新视频统计数据
- 触发场景：搜索、发现新作者/视频

### 2. **定时监控任务** (普通优先级)
- 监控列表中的作者定期刷新
- 爆款检测、数据更新
- 触发场景：APScheduler定时调度

### 3. **批量处理** (低优先级)
- `batch_refresh_authors_task`: 批量刷新多个作者
- 数据导入、历史数据补全
- 触发场景：手动触发、数据迁移

---

## 在代码中使用任务队列

### 入队任务

```python
from app.core.arq_tasks import get_arq_pool

# 获取ARQ pool
pool = await get_arq_pool()

# 入队任务
job = await pool.enqueue_job(
    'refresh_author_info_task',  # 任务函数名
    'MS4wLjABAAAA...',           # 参数
)

print(f"任务ID: {job.job_id}")
```

### 检查任务状态

```python
# 获取任务结果（会等待任务完成）
result = await job.result(timeout=30)
print(result)  # {'success': True, 'sec_uid': '...', 'nickname': '...'}
```

### 批量入队

```python
# 批量入队，减少网络开销
pool = await get_arq_pool()
jobs = []
for sec_uid in sec_uids:
    job = await pool.enqueue_job('refresh_author_info_task', sec_uid)
    jobs.append(job)

# 等待所有任务完成
results = await asyncio.gather(*[job.result() for job in jobs])
```

---

## 配置说明

### Redis配置 (config.py)
```python
REDIS_HOST = "localhost"
REDIS_PORT = 6379
REDIS_DB = 0
```

### Worker配置 (arq_tasks.py)
```python
class WorkerSettings:
    redis_settings = ARQ_REDIS_SETTINGS

    # 任务函数列表
    functions = [
        refresh_author_info_task,
        refresh_video_stats_task,
        batch_refresh_authors_task,
    ]

    # Worker配置
    max_jobs = 10              # 最大并发任务数
    job_timeout = 300          # 任务超时时间（秒）
    keep_result = 3600         # 结果保留时间（秒）
    max_tries = 3              # 最大重试次数
    retry_jobs = True          # 失败自动重试
```

---

## 监控和调试

### 查看系统日志
```bash
# 查看FastAPI日志（包含ARQ worker日志）
tail -f /tmp/fastapi.log

# 或者直接运行FastAPI查看实时日志
uvicorn app.main:app --reload
```

### 查看Redis队列状态
```bash
redis-cli
> KEYS arq:*
> LLEN arq:queue
```

---

## 故障排查

### 问题1: Worker未启动
**检查FastAPI日志:**
```bash
tail -f /tmp/fastapi.log | grep -E "ARQ|arq.worker"
```

**应该看到:**
```
[INFO] app.main: ARQ worker started in background
[INFO] arq.worker: Starting worker for 3 functions
```

### 问题2: Redis连接失败
**检查Redis服务:**
```bash
redis-cli ping
# 应该返回: PONG
```

**检查Redis配置:**
```python
# app/config.py
REDIS_HOST = "localhost"
REDIS_PORT = 6379
REDIS_DB = 0
```

### 问题3: 任务执行失败
**查看详细日志:**
```bash
tail -f /tmp/fastapi.log | grep ERROR
```

**任务会自动重试（最多3次）**

### 问题4: 任务堆积
**调整Worker并发数:**
```python
# app/core/arq_tasks.py
class WorkerSettings:
    max_jobs = 20  # 增加并发任务数（默认10）
```

---

## 总结

ARQ为抖音监控系统提供了：
- ✅ 真正的跨平台支持（Windows/macOS/Linux）
- ✅ 与FastAPI完美集成
- ✅ 优异的性能表现
- ✅ 简单可靠的API
- ✅ 自动启动，无需手动管理
- ✅ 适合实时数据刷新场景

**用户只需启动FastAPI，任务队列系统自动就绪！**

这是一个面向未来的架构选择，支持系统在不同平台上的开发和部署需求。
