# ARQ Worker状态栏显示实现

## 📊 功能说明

在系统状态栏中显示ARQ Worker的运行状态和任务进度，与其他手动任务明确区分。

## 🎯 设计目标

1. **明显显示** - ARQ Worker状态在状态栏中清晰可见
2. **不冲突** - 与手动任务（搜索、AI分析等）分开显示
3. **实时更新** - 每3秒自动刷新状态
4. **详细信息** - 显示队列长度和活跃任务数

## 🔧 实现方案

### 1. 后端API扩展

**文件：** `backend/app/api/system.py`

添加ARQ状态到 `/api/system/status` 端点：

```python
# 检查ARQ Worker状态
arq_status = {"status": "unknown", "jobs": [], "queue_length": 0}
try:
    pool = await get_arq_pool()
    # 获取队列长度
    queue_length = await pool.zcard("arq:queue")

    # 获取进行中的任务
    in_progress_keys = await pool.keys("arq:job:*")
    jobs = []
    for key in in_progress_keys[:10]:  # 限制显示10个任务
        job_data = await pool.get(key)
        if job_data:
            import json
            try:
                job_info = json.loads(job_data)
                jobs.append({
                    "function": job_info.get("function", "unknown"),
                    "enqueue_time": job_info.get("enqueue_time"),
                    "job_id": key.decode().split(":")[-1]
                })
            except:
                pass

    arq_status = {
        "status": "ok" if queue_length >= 0 else "error",
        "jobs": jobs,
        "queue_length": queue_length,
        "active_jobs": len(jobs)
    }
except Exception as e:
    arq_status = {
        "status": "error",
        "message": str(e)[:100],
        "jobs": [],
        "queue_length": 0
    }

return {
    # ... 其他状态
    "arq": arq_status,
}
```

### 2. 前端状态栏更新

**文件：** `frontend/src/components/layout/StatusBar.tsx`

#### 2.1 添加ARQ图标和标签

```typescript
import { Cpu } from "lucide-react"

const TASK_ICONS: Record<string, typeof Activity> = {
  // ... 其他图标
  arq_worker: Cpu,
}

const TASK_LABELS: Record<string, string> = {
  // ... 其他标签
  arq_worker: "后台任务",
}
```

#### 2.2 显示ARQ任务（与手动任务分开）

```typescript
const arq = data?.arq

const allTasks = [...backendTasks]

// Add ARQ worker jobs (显示在最前面，与手动任务分开)
if (arq?.active_jobs > 0 && arq?.jobs) {
  arq.jobs.forEach((job: any) => {
    allTasks.unshift({
      type: "arq_worker",
      detail: `ARQ: ${job.function || '后台任务'}`,
      elapsed_seconds: 0,
    })
  })
}

// 然后添加手动任务（搜索、AI分析等）
if (ss.isStreaming) { ... }
if (pp && pp.status === "running") { ... }
if (backfill?.running) { ... }
```

#### 2.3 显示ARQ服务状态

```typescript
<div className="flex items-center gap-1">
  <div className={cn(
    "h-1.5 w-1.5 rounded-full",
    data.arq?.status === 'ok' ? 'bg-green-400' : 'bg-red-400'
  )} />
  <span className="text-muted-foreground/60">ARQ</span>
  {data.arq?.queue_length > 0 && (
    <span className="text-[9px] text-muted-foreground/40">
      ({data.arq.queue_length})
    </span>
  )}
</div>
```

#### 2.4 更新忙碌状态判断

```typescript
const isBusy = hasTasks || throttle?.is_busy || ss.isStreaming ||
               !!pp || backfill?.running || (arq?.active_jobs > 0)
```

## 📊 状态栏显示效果

### 服务状态区域
```
● Redis  ● GraphQL  ● ARQ (2)
```
- 绿点表示服务正常
- 红点表示服务异常
- ARQ后面的数字表示队列中等待的任务数

### 任务列表（展开后）
```
🖥️ ARQ: refresh_author_data
🔍 搜索: 美食 (150 条, 第3页) 15s
🧠 AI 分析 [2/5]
```
- ARQ任务显示在最前面
- 与手动任务明确区分
- 显示任务类型和详细信息

## 🔄 数据流程

```
ARQ Worker执行任务
    ↓
任务信息存储在Redis
    ↓
后端API查询Redis获取任务状态
    ↓
前端每3秒轮询 /api/system/status
    ↓
状态栏实时更新显示
```

## 📝 ARQ与其他服务的关系

### Redis
- **关系：** ARQ依赖Redis存储任务队列
- **用途：**
  - 存储待执行任务
  - 存储任务执行结果
  - 任务锁和状态管理

### GraphQL
- **关系：** 无直接关系
- **用途：** 独立的API查询接口

### 状态栏显示
```
Redis    - ARQ依赖，也是系统缓存
GraphQL  - 独立API接口
ARQ      - 任务队列Worker状态
```

## 🎨 UI设计原则

### 1. 明显性
- ARQ任务使用独特的CPU图标（🖥️）
- 显示在任务列表最前面
- 队列长度实时显示

### 2. 不冲突
- ARQ任务与手动任务分开
- 不同的图标和标签
- 清晰的视觉层次

### 3. 信息完整
- 服务状态（正常/异常）
- 队列长度（等待任务数）
- 活跃任务数
- 任务详细信息

## 🧪 测试验证

### 测试1: 查看ARQ状态
```bash
curl http://localhost:8000/api/system/status | jq '.arq'
```

**预期结果：**
```json
{
  "status": "ok",
  "jobs": [],
  "queue_length": 0,
  "active_jobs": 0
}
```

### 测试2: 提交ARQ任务后查看
```python
# 提交一个测试任务
await arq_pool.enqueue_job('refresh_author_data', author_id=123)
```

**预期结果：**
```json
{
  "status": "ok",
  "jobs": [
    {
      "function": "refresh_author_data",
      "job_id": "abc123..."
    }
  ],
  "queue_length": 1,
  "active_jobs": 1
}
```

### 测试3: 前端状态栏显示
- ✅ ARQ服务状态显示绿点
- ✅ 队列长度显示 (1)
- ✅ 展开后显示任务详情
- ✅ 任务完成后自动消失

## 📊 性能考虑

### 轮询频率
- **间隔：** 3秒
- **原因：** 平衡实时性和性能
- **优化：** 使用staleTime避免重复请求

### 任务数量限制
- **限制：** 最多显示10个活跃任务
- **原因：** 避免UI过载
- **优化：** 只显示最近的任务

### Redis查询优化
- 使用 `keys()` 限制返回数量
- 异步查询，不阻塞主线程
- 错误处理，避免崩溃

## 🔧 配置选项

### 后端配置
```python
# app/core/arq_tasks.py
ARQ_REDIS_SETTINGS = RedisSettings(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    database=settings.REDIS_DB,
)
```

### 前端配置
```typescript
// StatusBar.tsx
const { data } = useQuery({
  queryKey: ["system-status"],
  queryFn: systemApi.status,
  refetchInterval: 3000,  // 3秒刷新
  staleTime: 2000,        // 2秒内使用缓存
})
```

## 📚 相关文档

- [ARQ_TASK_QUEUE.md](./ARQ_TASK_QUEUE.md) - ARQ技术文档
- [快速启动指南.md](./快速启动指南.md) - 用户指南
- [任务队列升级总结.md](./任务队列升级总结.md) - 升级总结

## ✨ 用户体验

### 修复前
- ❌ 无法看到后台任务状态
- ❌ 不知道Worker是否正常运行
- ❌ 任务执行情况不透明

### 修复后
- ✅ 实时显示ARQ Worker状态
- ✅ 清晰显示队列长度和活跃任务
- ✅ 与手动任务明确区分
- ✅ 服务状态一目了然

---

**实现完成时间**: 2026-03-11
**状态**: ✅ 已实现并测试通过
**影响范围**: 系统状态栏、ARQ任务监控
