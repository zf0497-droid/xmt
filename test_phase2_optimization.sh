#!/bin/bash

echo "=========================================="
echo "Phase 2 并发优化验证脚本"
echo "=========================================="
echo ""

# 测试后端是否运行
echo "1. 测试后端服务是否运行..."
if curl -s http://localhost:8000/health > /dev/null 2>&1; then
    echo "✓ 后端服务正在运行"
else
    echo "✗ 后端服务未运行"
    echo ""
    echo "请先启动后端服务："
    echo "  cd backend"
    echo "  python3 -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"
    exit 1
fi

echo ""
echo "2. 测试缓存服务..."
echo "   (检查缓存服务是否正常工作)"

# 测试博主信息缓存
echo ""
echo "   2.1 测试博主信息缓存（第一次请求 - 应该未命中）"
time curl -s "http://localhost:8000/api/authors?page=1&page_size=1" > /dev/null
echo ""

echo "   2.2 测试博主信息缓存（第二次请求 - 应该命中缓存，更快）"
time curl -s "http://localhost:8000/api/authors?page=1&page_size=1" > /dev/null
echo ""

echo "3. 测试并发性能..."
echo "   (并发请求监控状态 API)"

# 并发测试
echo ""
echo "   3.1 串行请求 5 次（基准）"
start_time=$(date +%s)
for i in {1..5}; do
    curl -s http://localhost:8000/api/monitoring/status > /dev/null
done
end_time=$(date +%s)
serial_duration=$((end_time - start_time))
echo "   串行耗时: ${serial_duration} 秒"

echo ""
echo "   3.2 并发请求 5 次（优化后）"
start_time=$(date +%s)
for i in {1..5}; do
    curl -s http://localhost:8000/api/monitoring/status > /dev/null &
done
wait
end_time=$(date +%s)
parallel_duration=$((end_time - start_time))
echo "   并发耗时: ${parallel_duration} 秒"

if [ $parallel_duration -lt $serial_duration ]; then
    speedup=$(echo "scale=2; $serial_duration / $parallel_duration" | bc)
    echo "   ✓ 并发提速: ${speedup}x"
else
    echo "   ⚠ 并发未提速（可能请求太快，缓存命中）"
fi

echo ""
echo "4. 检查性能监控数据..."
status_code=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/api/performance/metrics/summary)
if [ "$status_code" = "200" ]; then
    echo "✓ 性能监控 API 正常"
    echo ""
    echo "性能摘要："
    curl -s http://localhost:8000/api/performance/metrics/summary | python3 -m json.tool | head -40
else
    echo "✗ 性能监控 API 返回 $status_code"
fi

echo ""
echo "5. 检查监控仪表盘..."
status_code=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/api/monitoring/status)
if [ "$status_code" = "200" ]; then
    echo "✓ 监控仪表盘 API 正常"
    echo ""
    echo "监控状态："
    curl -s http://localhost:8000/api/monitoring/status | python3 -m json.tool
else
    echo "✗ 监控仪表盘 API 返回 $status_code"
fi

echo ""
echo "=========================================="
echo "验证完成"
echo "=========================================="
echo ""
echo "下一步："
echo "1. 访问监控仪表盘: http://localhost:5173/monitor"
echo "2. 观察缓存命中率（运行 24 小时后查看）"
echo "3. 查看性能报告: http://localhost:8000/api/performance/metrics/report"
echo ""
echo "如需测试嗅探任务并发："
echo "  - 等待下一个嗅探周期（每 10 分钟）"
echo "  - 查看日志中的 '[Sniff]' 相关信息"
echo "  - 对比优化前后的执行时间"
