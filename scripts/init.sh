#!/bin/bash
# Initialize the project for local development

set -e

echo "=== Douyin Monitor - 项目初始化 ==="

# Create data directories
mkdir -p data/db data/downloads data/whisper data/media

# Backend setup
echo ""
echo "--- 后端设置 ---"
cd backend
if [ ! -d "venv" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv venv
fi
source venv/bin/activate
echo "Installing Python dependencies..."
pip install -r requirements.txt
cd ..

# Frontend setup
echo ""
echo "--- 前端设置 ---"
cd frontend
echo "Installing Node dependencies..."
npm install
cd ..

# Environment file
if [ ! -f ".env" ]; then
    echo ""
    echo "--- 创建环境变量文件 ---"
    cp .env.example .env
    echo "已创建 .env 文件，请编辑填入抖音 Cookie"
fi

echo ""
echo "=== 初始化完成 ==="
echo ""
echo "启动后端: cd backend && source venv/bin/activate && uvicorn app.main:app --reload --port 8000"
echo "启动前端: cd frontend && npm run dev"
echo ""
echo "或使用 Docker: docker-compose up -d"
