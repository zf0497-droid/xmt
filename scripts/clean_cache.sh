#!/bin/bash
# 缓存清理脚本 - 释放约8.5G空间

cd "$(dirname "$0")/.."

echo "开始清理缓存..."

# 清理TTS语音缓存 (5.9G)
if [ -d "backend/data/local_tts" ]; then
    echo "清理TTS缓存..."
    rm -rf backend/data/local_tts/*
    echo "✓ TTS缓存已清理"
fi

# 清理数据缓存 (2.2G)
if [ -d "backend/data/local_dh" ]; then
    echo "清理数据缓存..."
    rm -rf backend/data/local_dh/*
    echo "✓ 数据缓存已清理"
fi

# 清理媒体文件 (308M)
if [ -d "backend/data/media" ]; then
    echo "清理媒体文件..."
    rm -rf backend/data/media/*
    echo "✓ 媒体文件已清理"
fi

# 清理下载文件 (62M)
if [ -d "backend/data/downloads" ]; then
    echo "清理下载文件..."
    rm -rf backend/data/downloads/*
    echo "✓ 下载文件已清理"
fi

# 清理日志文件
if [ -f "backend/backend.log" ]; then
    echo "清理日志文件..."
    > backend/backend.log
    > backend/worker_normal.log
    > backend/worker_high.log
    echo "✓ 日志文件已清理"
fi

echo ""
echo "缓存清理完成！预计释放约8.5G空间"
echo "数据库文件已保留"
