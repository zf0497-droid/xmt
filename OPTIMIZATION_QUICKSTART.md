# 抖音监控系统优化 - 快速启动指南

## Phase 0: 性能基线测试 ✅ 已完成

### 已实施的功能

1. **性能监控服务** (`performance_monitor_service.py`)
   - API 调用监控（端点、响应时间、成功率）
   - 任务执行监控（执行时间、处理项数）
   - 队列统计监控（队列长度、待处理任务）
   - 博主检查监控（检查间隔、生命周期阶段、视频数）

2. **核心模块集成**
   - ✅ `crawler.py` - API 调用性能监控
   - ✅ `scheduler_service.py` - 任务执行性能监控
   - ✅ `arq_tasks.py` - ARQ 任务性能监控

3. **性能监控 API** (`/api/performance/*`)
   - `/metrics/summary` - 性能指标摘要
   - `/metrics/report?days=7` - 性能基线报告
   - `/metrics/api-calls` - API 调用统计
   - `/metrics/tasks` - 任务执行统计
   - `/metrics/authors` - 博主检查统计

### 立即开始数据收集

```bash
# 1. 进入项目目录
cd /Users/sh.zqq.com/Documents/华东生产/OPENCODE/douyin-monitor_副本2

# 2. 启动后端服务（性能监控自动启动）
cd backend
python3 -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 3. 验证性能监控是否工作（新终端）
curl http://localhost:8000/api/performance/metrics/summary
```

### 查看实时数据

```bash
# 查看 API 调用统计（最近 24 小时）
curl http://localhost:8000/api/performance/metrics/api-calls?hours=24 | python3 -m json.tool

# 查看任务执行统计
curl http://localhost:8000/api/performance/metrics/tasks?hours=24 | python3 -m json.tool

# 查看博主检查统计
curl http://localhost:8000/api/performance/metrics/authors?hours=24 | python3 -m json.tool
```

### 数据收集计划

**收集周期**: 7 天（建议）

**预期数据**:
- API 调用：10,000 - 20,000 次/天
- 任务执行：500 - 1,000 次/天
- 博主检查：200 - 500 次/天
- 数据大小：5-10 MB/天

**数据位置**: `data/performance_metrics/*.jsonl`

### 7 天后生成报告

```bash
# 生成完整性能基线报告
curl http://localhost:8000/api/performance/metrics/report?days=7 > performance_baseline_report.json

# 查看报告
cat performance_baseline_report.json | python3 -m json.tool
```

---

## Phase 1: 可观测性增强 ⏳ 待实施

### 计划实施内容

1. **监控仪表盘** (`MonitorDashboard.tsx`)
   - 实时监控状态展示
   - 博主监控列表（下次检查时间、当前间隔）
   - 性能指标可视化
   - 生命周期分布统计

2. **监控日志增强**
   - 统一日志格式
   - 结构化日志（JSON）
   - 关键节点日志

3. **实时状态 API**
   - `GET /api/monitor/status` - 当前监控状态
   - `GET /api/monitor/authors` - 博主监控列表
   - `GET /api/monitor/queue` - ARQ 队列状态

### 预计工作量
3-5 天

---

## Phase 2: 性能优化（并发） ⏳ 待实施

### 计划实施内容

1. **并发 API 调用**
   - 任务内并发（asyncio.gather）
   - 多 Worker 并发
   - 目标：总执行时间降低 50%

2. **并发控制**
   - 信号量控制
   - 优先级队列
   - 动态调整并发数

3. **缓存优化**
   - Redis 缓存热门数据
   - 本地内存缓存（LRU）
   - 缓存预热

4. **API 限流保护**
   - 令牌桶算法
   - 请求排队
   - 降级策略

### 预计工作量
3-5 天

---

## Phase 3: 智能调度 ⏳ 待实施

### 计划实施内容

1. **生命周期策略优化**
   - 超新视频阶段（< 6h）：10 分钟
   - 新视频阶段（6-24h）：30 分钟
   - 增长阶段（24-72h）：2 小时
   - 稳定阶段（72-168h）：6 小时
   - 冷却阶段（>= 168h）：24 小时

2. **数据变化率检测**
   - 计算视频数据变化率
   - 检测异常变化
   - 根据变化率调整监控频率

3. **爆款检测**
   - 检测爆款视频（播放量 > 100万）
   - 爆款视频 5 分钟高频监控
   - 持续 24 小时后恢复正常

4. **智能批量调度**
   - 按优先级排序
   - 批量处理
   - 限流控制

### 预计工作量
5-7 天

---

## 总体进度

- ✅ **Phase 0**: 性能基线测试（已完成）
- ⏳ **Phase 1**: 可观测性增强（待实施）
- ⏳ **Phase 2**: 性能优化（待实施）
- ⏳ **Phase 3**: 智能调度（待实施）

**总工作量估算**: 15-22 天

---

## 关键文件清单

### Phase 0 已创建/修改的文件

| 文件 | 状态 | 说明 |
|------|------|------|
| `backend/app/services/performance_monitor_service.py` | ✅ 新建 | 性能监控服务 |
| `backend/app/api/performance.py` | ✅ 新建 | 性能监控 API |
| `backend/app/api/router.py` | ✅ 修改 | 注册性能监控路由 |
| `backend/app/core/crawler.py` | ✅ 修改 | 集成性能监控 |
| `backend/app/services/scheduler_service.py` | ✅ 修改 | 集成性能监控 |
| `backend/app/core/arq_tasks.py` | ✅ 修改 | 集成性能监控 |
| `backend/test_performance_monitor.py` | ✅ 新建 | 测试脚本 |
| `PHASE0_IMPLEMENTATION_REPORT.md` | ✅ 新建 | 实施报告 |

### Phase 1-3 待创建/修改的文件

详见各 Phase 的实施计划。

---

## 验证清单

### Phase 0 验证

- [x] 性能监控服务测试通过
- [x] API 端点可访问
- [x] 数据目录创建成功
- [ ] 运行 24 小时后验证数据收集
- [ ] 运行 7 天后生成性能基线报告

### 下一步

1. **立即**: 启动后端服务，开始数据收集
2. **24 小时后**: 验证数据收集是否正常
3. **7 天后**: 生成性能基线报告，分析优化空间
4. **报告分析后**: 开始实施 Phase 1

---

## 技术支持

如有问题，请查看：
- 详细实施报告: `PHASE0_IMPLEMENTATION_REPORT.md`
- 测试脚本: `backend/test_performance_monitor.py`
- 性能监控服务: `backend/app/services/performance_monitor_service.py`

---

**最后更新**: 2026-03-13
**当前阶段**: Phase 0 已完成，等待数据收集
**下一阶段**: Phase 1 - 可观测性增强
