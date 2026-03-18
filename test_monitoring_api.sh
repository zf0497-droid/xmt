#!/bin/bash

echo "=========================================="
echo "监控 API 测试脚本"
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
    echo "  python3 -m uvicorn app.main:app --reload"
    exit 1
fi

echo ""
echo "2. 测试监控状态 API..."
status_code=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/api/monitoring/status)
if [ "$status_code" = "200" ]; then
    echo "✓ /api/monitoring/status 返回 200"
    curl -s http://localhost:8000/api/monitoring/status | python3 -m json.tool | head -20
else
    echo "✗ /api/monitoring/status 返回 $status_code"
    curl -s http://localhost:8000/api/monitoring/status
fi

echo ""
echo "3. 测试博主列表 API..."
status_code=$(curl -s -o /dev/null -w "%{http_code}" "http://localhost:8000/api/monitoring/authors?page=1&page_size=5")
if [ "$status_code" = "200" ]; then
    echo "✓ /api/monitoring/authors 返回 200"
    curl -s "http://localhost:8000/api/monitoring/authors?page=1&page_size=5" | python3 -m json.tool | head -30
else
    echo "✗ /api/monitoring/authors 返回 $status_code"
    curl -s "http://localhost:8000/api/monitoring/authors?page=1&page_size=5"
fi

echo ""
echo "4. 测试队列状态 API..."
status_code=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/api/monitoring/queue)
if [ "$status_code" = "200" ]; then
    echo "✓ /api/monitoring/queue 返回 200"
    curl -s http://localhost:8000/api/monitoring/queue | python3 -m json.tool
else
    echo "✗ /api/monitoring/queue 返回 $status_code"
    curl -s http://localhost:8000/api/monitoring/queue
fi

echo ""
echo "=========================================="
echo "测试完成"
echo "=========================================="
echo ""
echo "如果所有测试都通过，请刷新前端页面："
echo "  http://localhost:5173/monitor"
