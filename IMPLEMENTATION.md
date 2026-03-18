# 统一数据刷新机制与意向数据补全 - 实施文档

## 概述

本次实施完成了数据刷新机制的增强，解决了博主意向数据缺失的问题。采用现有的配置系统（基于文件的 settings.json），无需额外的数据库配置表。

## 实施内容

### 1. 配置系统增强 ✅

#### 在 `app.config.Settings` 中添加新配置项

| 配置键 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `refresh_comment_cache_hours` | 24 | int | 评论缓存时间（小时） |
| `refresh_video_limit_per_author` | 10 | int | 每个博主获取视频数量 |
| `backfill_enabled` | true | bool | 是否启用批量补全 |
| `backfill_batch_size` | 100 | int | 每次批量处理博主数量 |
| `backfill_hour` | 2 | int | 批量补全执行时间（小时，0-23） |

#### 配置文件位置
- 配置保存在：`backend/data/db/settings.json`
- 通过前端设置页面修改后自动持久化

### 2. 增强现有 ARQ 任务 ✅

#### 增强 `refresh_author_info_task`
- **文件**: `backend/app/core/arq_tasks.py`
- **改动**: 刷新博主信息后，自动为其视频入队评论获取任务
- **逻辑**:
  1. 刷新博主基本信息
  2. 获取博主最近的视频（数量由 `refresh_video_limit_per_author` 配置决定）
  3. 为有评论的视频入队 `fetch_and_analyze_comments_task`

#### 增强 `fetch_and_analyze_comments_task`
- **文件**: `backend/app/core/arq_tasks.py`
- **改动**: 获取评论后，自动更新博主的意向缓存
- **逻辑**:
  1. 检查评论缓存（由 `refresh_comment_cache_hours` 配置决定）
  2. 获取视频评论并保存
  3. 调用 `update_intention_cache()` 更新博主意向数据
  4. 更新 `avg_intention_count` 和 `intention_work_rate` 字段

### 3. 批量补全任务 ✅

#### 新增 `backfill_intention_data_task`
- **文件**: `backend/app/core/arq_tasks.py`
- **功能**: 批量补全所有博主的意向数据
- **逻辑**:
  1. 查询需要补全的博主（`intention_cache_updated_at` 为 NULL 或超过 7 天）
  2. 限制每次处理数量（由 `backfill_batch_size` 配置决定）
  3. 为每个博主的视频入队评论获取任务
  4. 只处理有评论且未获取过评论的视频

#### 添加定时调度
- **文件**: `backend/app/services/scheduler_service.py`
- **功能**: 每天定时执行批量补全（时间由 `backfill_hour` 配置决定）
- **任务**: `_backfill_intention_data_job`

### 4. 前端设置页面增强 ✅

在现有的设置页面中添加了三个新的配置区域：

1. **数据刷新配置**
   - 评论缓存时间（1-168小时）
   - 每个博主获取视频数量（5-50个）

2. **批量补全配置**
   - 启用/禁用开关
   - 每批处理博主数量（10-500）
   - 执行时间（0-23点）

## 数据流程

```
APScheduler 定时检查（每5分钟）
    ↓
决定博主需要刷新（自适应间隔）
    ↓
入队 refresh_author_info_task
    ↓
ARQ 执行：刷新博主信息
    ↓
获取博主的视频列表（最近N个，可配置）
    ↓
为每个有评论的视频入队 fetch_and_analyze_comments_task
    ↓
ARQ 执行：获取评论并保存（检查缓存）
    ↓
自动调用 update_intention_cache()
    ↓
更新博主的 avg_intention_count 和 intention_work_rate
    ↓
完成！博主现在有完整的意向数据
```

## 测试验证

### 1. 启动后端服务
```bash
cd backend
python -m uvicorn app.main:app --reload
```

### 2. 验证步骤

#### 后端验证
1. 访问 `http://localhost:8000/api/settings` 查看所有配置
2. 检查配置文件 `backend/data/db/settings.json` 是否包含新配置项

#### 前端验证
1. 启动前端：`cd frontend && npm run dev`
2. 访问设置页面
3. 查看"数据刷新配置"和"批量补全配置"区域
4. 尝试修改配置值并保存
5. 刷新页面，确认配置值已持久化

#### 集成验证
1. 添加一个新博主到监控列表
2. 等待 5-10 分钟（或手动触发刷新）
3. 检查博主的 `avg_intention_count` 和 `intention_work_rate` 是否有值
4. 检查视频的 `comments_fetched_at` 是否已更新

#### 批量补全验证
1. 等待定时任务执行（默认凌晨2点）或手动触发
2. 查询数据库：
   ```sql
   SELECT COUNT(*) FROM authors WHERE intention_cache_updated_at IS NOT NULL;
   SELECT COUNT(*) FROM videos WHERE comments_fetched_at IS NOT NULL;
   ```
3. 前端检查：博主列表是否显示意向数据

## 配置管理

### 通过 UI 修改配置
1. 访问设置页面
2. 找到"数据刷新配置"或"批量补全配置"区域
3. 调整滑块或开关
4. 点击"保存设置"

### 通过 API 修改配置
```bash
# 更新配置
curl -X PUT http://localhost:8000/api/settings \
  -H "Content-Type: application/json" \
  -d '{
    "refresh_comment_cache_hours": 48,
    "refresh_video_limit_per_author": 20,
    "backfill_enabled": true,
    "backfill_batch_size": 50,
    "backfill_hour": 3
  }'

# 获取配置
curl http://localhost:8000/api/settings
```

## 注意事项

1. **配置立即生效**: 修改配置后保存到 `settings.json`，下次任务执行时会使用新值
2. **批量补全性能**: 首次运行可能需要较长时间，建议在低峰期执行
3. **API 限流**: 大量评论获取可能触发抖音 API 限流，已实现可配置的缓存机制
4. **配置文件备份**: 建议定期备份 `backend/data/db/settings.json`

## 文件清单

### 修改文件
- `backend/app/config.py` - 添加新配置项
- `backend/app/api/settings.py` - 添加新配置的 API 支持
- `backend/app/core/arq_tasks.py` - 增强任务逻辑
- `backend/app/services/scheduler_service.py` - 添加批量补全调度
- `frontend/src/pages/Settings.tsx` - 添加配置 UI
- `frontend/src/App.tsx` - 移除独立配置页面路由

### 删除文件
- `backend/app/models/system_config.py` - 不需要数据库配置表
- `backend/app/services/config_service.py` - 使用现有配置系统
- `backend/app/api/system_config.py` - 不需要独立 API
- `frontend/src/pages/SystemConfig.tsx` - 整合到设置页面

## 架构决策

### 为什么不使用数据库配置？

1. **避免重复**: 系统已有基于文件的配置系统（`settings.json`），运行良好
2. **简化架构**: 不需要额外的数据库表、模型、服务层
3. **统一管理**: 所有配置在一个地方管理，前端 UI 统一
4. **易于备份**: 单个 JSON 文件，易于版本控制和备份

### 配置系统对比

| 特性 | 文件配置 | 数据库配置 |
|------|---------|-----------|
| 实现复杂度 | 低 | 高 |
| 备份恢复 | 简单 | 需要数据库备份 |
| 版本控制 | 友好 | 不友好 |
| 运行时修改 | 支持 | 支持 |
| 多实例同步 | 需要文件同步 | 自动同步 |

对于单实例部署的系统，文件配置是更好的选择。

## 总结

本次实施完成了：
- ✅ 可配置的刷新策略
- ✅ 自动化意向数据更新
- ✅ 完整的数据刷新流程
- ✅ 历史数据批量补全
- ✅ 保持架构简洁清晰
- ✅ 统一的配置管理

系统现在可以自动维护博主的意向数据，无需手动干预。所有配置通过设置页面统一管理，简单直观。
