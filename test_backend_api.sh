#!/bin/bash

echo "=========================================="
echo "后端 API 测试脚本"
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
response=$(curl -s -w "\n%{http_code}" http://localhost:8000/api/monitor/status)
http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | head -n-1)

if [ "$http_code" = "200" ]; then
    echo "✓ /api/monitor/status 返回 200"
    echo "响应数据: $body" | head -c 200
    echo "..."
else
    echo "✗ /api/monitor/status 返回 $http_code"
    echo "响应: $body"
fi

echo ""
echo "3. 测试博主列表 API..."
response=$(curl -s -w "\n%{http_code}" "http://localhost:8000/api/monitor/authors?page=1&page_size=20")
http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | head -n-1)

if [ "$http_code" = "200" ]; then
    echo "✓ /api/monitor/authors 返回 200"
    echo "响应数据: $body" | head -c 200
    echo "..."
else
    echo "✗ /api/monitor/authors 返回 $http_code"
    echo "响应: $body"
fi

echo ""
echo "4. 测试队列状态 API..."
response=$(curl -s -w "\n%{http_code}" http://localhost:8000/api/monitor/queue)
http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | head -n-1)

if [ "$http_code" = "200" ]; then
    echo "✓ /api/monitor/queue 返回 200"
    echo "响应数据: $body" | head -c 200
    echo "..."
else
    echo "✗ /api/monitor/queue 返回 $http_code"
    echo "响应: $body"
fi

echo ""
echo "=========================================="
echo "测试完成"
echo "=========================================="
