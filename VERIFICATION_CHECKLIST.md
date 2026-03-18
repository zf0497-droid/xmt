# 监控系统验证清单

## 前置条件
- ✅ Phase 0 和 Phase 1 代码已实施
- ✅ 前端 table 组件问题已修复

## 验证步骤

### 1. 启动后端服务

```bash
cd /Users/sh.zqq.com/Documents/华东生产/OPENCODE/douyin-monitor_副本2/backend
python3 -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**预期结果**：
- ✅ 服务启动成功
- ✅ 看到 "Application startup complete"
- ✅ 没有导入错误

### 2. 测试后端 API

```bash
# 测试性能监控 API
curl http://localhost:8000/api/performance/metrics/summary

# 测试监控状态 API
curl http://localhost:8000/api/monitor/status

# 测试博主列表 API
curl http://localhost:8000/api/monitor/authors?page=1&page_size=20

# 测试队列状态 API
curl http://localhost:8000/api/monitor/queue
```

**预期结果**：
- ✅ 所有 API 返回 JSON 数据
- ✅ 没有 500 错误
- ✅ 数据格式正确

### 3. 启动前端服务

```bash
cd /Users/sh.zqq.com/Documents/华东生产/OPENCODE/douyin-monitor_副本2/frontend
npm run dev
```

**预期结果**：
- ✅ 服务启动成功
- ✅ 看到 "Local: http://localhost:5173/"
- ✅ 没有编译错误

### 4. 访问监控仪表盘

打开浏览器访问：`http://localhost:5173/monitor`

**预期结果**：
- ✅ 页面加载成功
- ✅ 看到 4 个统计卡片
- ✅ 看到运行中的任务列表
- ✅ 看到博主监控列表
- ✅ 看到 ARQ 队列状态
- ✅ 没有控制台错误

### 5. 测试交互功能

**刷新按钮**：
- ✅ 点击刷新按钮
- ✅ 看到加载动画
- ✅ 数据更新

**分页导航**：
- ✅ 点击"下一页"
- ✅ 博主列表更新
- ✅ 页码显示正确

**自动刷新**：
- ✅ 等待 30 秒
- ✅ 数据自动更新

### 6. 验证数据准确性

**统计卡片**：
- ✅ 监控中的博主数量正确
- ✅ 视频总数正确
- ✅ 运行中的任务数正确
- ✅ 队列长度正确

**博主列表**：
- ✅ 博主信息显示完整
- ✅ 生命周期标签正确
- ✅ 时间格式正确
- ✅ 下次检查时间计算正确

### 7. 验证性能数据收集

```bash
# 检查性能数据文件
ls -lh /Users/sh.zqq.com/Documents/华东生产/OPENCODE/douyin-monitor_副本2/data/performance_metrics/

# 查看 API 调用数据
tail -f /Users/sh.zqq.com/Documents/华东生产/OPENCODE/douyin-monitor_副本2/data/performance_metrics/api_calls_*.jsonl

# 查看任务执行数据
tail -f /Users/sh.zqq.com/Documents/华东生产/OPENCODE/douyin-monitor_副本2/data/performance_metrics/task_executions_*.jsonl
```

**预期结果**：
- ✅ 数据目录存在
- ✅ 有 JSONL 文件生成
- ✅ 文件内容格式正确

## 常见问题排查

### 问题 1: 后端启动失败

**症状**：导入错误、模块未找到

**解决方案**：
```bash
# 检查 Python 版本
python3 --version  # 应该是 3.10+

# 重新安装依赖
cd backend
pip3 install -r requirements.txt
```

### 问题 2: 前端编译错误

**症状**：找不到模块、类型错误

**解决方案**：
```bash
# 重新安装依赖
cd frontend
npm install

# 清除缓存
rm -rf node_modules/.vite
npm run dev
```

### 问题 3: API 返回 404

**症状**：`/api/monitor/*` 返回 404

**解决方案**：
- 检查 `backend/app/api/router.py` 是否正确导入 `monitor_router`
- 检查后端日志是否有错误
- 重启后端服务

### 问题 4: 前端页面空白

**症状**：页面加载但没有内容

**解决方案**：
- 打开浏览器开发者工具（F12）
- 查看 Console 是否有错误
- 查看 Network 是否有 API 请求失败
- 检查 API 地址是否正确（应该是 `/api/monitor/*`）

### 问题 5: 数据不更新

**症状**：页面显示但数据不刷新

**解决方案**：
- 检查后端是否有监控任务在运行
- 检查数据库是否有博主数据
- 手动触发一次监控任务
- 查看后端日志

## 验证完成标准

- ✅ 后端服务正常运行
- ✅ 前端服务正常运行
- ✅ 监控仪表盘可访问
- ✅ 所有 API 正常响应
- ✅ 数据显示正确
- ✅ 交互功能正常
- ✅ 性能数据正在收集
- ✅ 没有控制台错误

## 下一步

验证完成后：
1. 让系统运行 7 天收集性能数据
2. 生成性能基线报告
3. 开始 Phase 2 实施

---

**创建时间**: 2026-03-13
**验证人**: 待填写
**验证状态**: 待验证
