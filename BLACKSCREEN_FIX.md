# 监控页面黑屏问题 - 已修复

## 问题原因

路由冲突：`app/api/settings.py` 中已经有 `/monitor/status` 路由，导致我们新创建的监控 API 无法正常工作。

## 解决方案

已将新的监控 API 路由前缀从 `/monitor` 改为 `/monitoring`，避免冲突。

## 修复步骤

### 1. 重启后端服务

**重要：必须重启后端服务才能加载新的路由配置**

```bash
# 停止当前运行的后端服务（Ctrl+C）

# 重新启动
cd backend
python3 -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. 验证 API 是否正常

```bash
# 运行测试脚本
chmod +x test_monitoring_api.sh
./test_monitoring_api.sh
```

**预期结果**：
- ✓ /api/monitoring/status 返回 200
- ✓ /api/monitoring/authors 返回 200
- ✓ /api/monitoring/queue 返回 200

### 3. 刷新前端页面

前端已自动更新为使用新的 API 路径 `/api/monitoring/*`

```bash
# 如果前端正在运行，直接刷新浏览器
# 访问: http://localhost:5173/monitor

# 如果前端未运行，启动它
cd frontend
npm run dev
```

## 修改的文件

1. **backend/app/api/monitor.py**
   - 路由前缀：`/monitor` → `/monitoring`
   - 新的 API 路径：
     - `/api/monitoring/status`
     - `/api/monitoring/authors`
     - `/api/monitoring/queue`

2. **frontend/src/pages/MonitorDashboard.tsx**
   - API 调用路径已更新为 `/api/monitoring/*`

## 验证清单

- [ ] 后端服务已重启
- [ ] 运行 `./test_monitoring_api.sh` 所有测试通过
- [ ] 访问 `http://localhost:5173/monitor` 页面正常显示
- [ ] 看到 4 个统计卡片
- [ ] 看到博主监控列表
- [ ] 没有控制台错误

## 如果仍然有问题

### 检查后端日志

查看后端启动日志，确认没有导入错误：

```bash
# 应该看到类似的输出
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000
```

### 检查浏览器控制台

打开浏览器开发者工具（F12），查看：
1. Console 标签 - 是否有 JavaScript 错误
2. Network 标签 - API 请求是否返回 200

### 手动测试 API

```bash
# 测试监控状态
curl http://localhost:8000/api/monitoring/status

# 测试博主列表
curl "http://localhost:8000/api/monitoring/authors?page=1&page_size=5"

# 测试队列状态
curl http://localhost:8000/api/monitoring/queue
```

## 总结

问题已修复，只需重启后端服务即可。新的 API 路径为 `/api/monitoring/*`，避免了与现有路由的冲突。

---

**修复时间**: 2026-03-13
**状态**: 已修复，待验证
