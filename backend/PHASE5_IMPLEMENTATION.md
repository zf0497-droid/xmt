# Phase 5: 评论获取与意向分析 - 实施完成

## 实施概述

已成功实施视频评论自动获取和意向分析功能，包括：

1. ✅ 新增ARQ任务：`fetch_and_analyze_comments_task`
2. ✅ 修改视频刷新任务：在`refresh_video_stats_task`中触发评论获取
3. ✅ 注册任务到WorkerSettings
4. ✅ 添加辅助函数：`enqueue_comments_fetch`
5. ✅ Video模型已有`comments_fetched_at`字段

## 核心功能

### 1. fetch_and_analyze_comments_task

**位置**: `/backend/app/core/arq_tasks.py` (第159-250行)

**功能**:
- 检查评论是否在24小时内已获取，避免重复
- 调用`fetch_video_comments`获取评论数据（最多5页）
- 保存评论到`comments`表（包括回复）
- 更新`video.comments_fetched_at`时间戳
- 调用`IntentionService.calculate_video_intention_rate`计算意向率
- 返回意向分析结果

**参数**:
- `ctx`: ARQ上下文
- `aweme_id`: 视频ID

**返回**:
```python
{
    "success": True,
    "aweme_id": "...",
    "comment_count": 150,
    "intention_analysis": {
        "intention_rate": 12.5,
        "intention_count": 18,
        "total_count": 144
    }
}
```

### 2. 修改refresh_video_stats_task

**位置**: `/backend/app/core/arq_tasks.py` (第119-156行)

**新增逻辑**:
```python
# Trigger comment fetch if video has comments
comment_count = video_data.get("comment_count", 0)
if comment_count > 0:
    result = await db.execute(select(Video).where(Video.aweme_id == aweme_id))
    video = result.scalar_one_or_none()
    if video:
        pool = await get_arq_pool()
        await pool.enqueue_job('fetch_and_analyze_comments_task', aweme_id)
        logger.info(f"[ARQ] Triggered comment fetch for video {aweme_id}")
```

### 3. 辅助函数

**_save_comment_from_task** (第253-280行)
- 保存或更新单条评论
- 处理评论去重（基于comment_id）
- 更新点赞数和回复数

**enqueue_comments_fetch** (第377-381行)
- 手动触发评论获取任务
- 返回job_id用于状态追踪

## 工作流程

```
视频刷新任务
    ↓
检查comment_count > 0
    ↓
触发评论获取任务
    ↓
检查24小时内是否已获取
    ↓
调用fetch_video_comments
    ↓
保存评论到数据库
    ↓
更新comments_fetched_at
    ↓
获取作者行业信息
    ↓
计算意向率
    ↓
返回分析结果
```

## 依赖关系

- `app.core.crawler.fetch_video_comments` - 评论爬取
- `app.services.intention_service.IntentionService` - 意向分析
- `app.models.comment.Comment` - 评论模型
- `app.models.video.Video` - 视频模型（含comments_fetched_at字段）
- `app.models.author.Author` - 作者模型（含industry字段）

## 配置参数

- **评论获取频率**: 24小时（在任务中硬编码）
- **评论页数限制**: 5页（max_pages=5）
- **任务超时**: 300秒（WorkerSettings.job_timeout）
- **最大重试次数**: 3次（WorkerSettings.max_tries）

## 测试验证

运行测试脚本：
```bash
cd backend
source venv/bin/activate
python test_phase5.py
```

测试结果：
- ✅ 任务已注册到WorkerSettings
- ✅ enqueue_comments_fetch函数签名正确
- ✅ fetch_and_analyze_comments_task结构正确
- ✅ 所有测试通过

## 使用示例

### 手动触发评论获取
```python
from app.core.arq_tasks import enqueue_comments_fetch

# 触发评论获取
job_id = await enqueue_comments_fetch("7123456789012345678")
print(f"Job ID: {job_id}")
```

### 查询任务状态
```python
from app.core.arq_tasks import get_job_status

status = await get_job_status(job_id)
print(status)
# {
#     'id': 'xxx',
#     'status': 'complete',
#     'result': {...},
#     'enqueue_time': '2026-03-11T10:00:00',
#     'start_time': '2026-03-11T10:00:01',
#     'finish_time': '2026-03-11T10:00:15'
# }
```

## 注意事项

1. **24小时去重**: 评论获取有24小时冷却期，避免频繁请求
2. **行业依赖**: 意向分析需要作者设置industry字段
3. **异步执行**: 评论获取在后台异步执行，不阻塞视频刷新
4. **错误处理**: 任务失败会自动重试3次
5. **日志记录**: 所有关键步骤都有详细日志

## 相关文件

- `/backend/app/core/arq_tasks.py` - ARQ任务定义
- `/backend/app/models/video.py` - Video模型（含comments_fetched_at）
- `/backend/app/models/comment.py` - Comment模型
- `/backend/app/services/intention_service.py` - 意向分析服务
- `/backend/app/services/comment_service.py` - 评论批量获取服务
- `/backend/app/core/crawler.py` - 评论爬取函数
- `/backend/test_phase5.py` - 测试脚本

## 下一步

Phase 5已完成，可以继续实施后续阶段或进行集成测试。
