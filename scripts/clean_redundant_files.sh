#!/bin/bash
# 清理冗余文件 - 释放约60-80M空间

cd "$(dirname "$0")/.."

echo "开始清理冗余文件..."

# 1. 清理数据库备份 (49M)
echo "清理数据库备份..."
rm -f backend/data/db/monitor_backup_*.db
rm -f backend/data/db/monitor_backup_*.db-shm
rm -f backend/data/db/monitor_backup_*.db-wal
echo "✓ 数据库备份已清理"

# 2. 清理测试文件
echo "清理测试文件..."
rm -f backend/test_*.py
echo "✓ 测试文件已清理"

# 3. 清理文档备份
echo "清理文档备份..."
rm -f backend/PHASE*.md
rm -f backend/MIGRATION_REPORT.md
rm -f backend/SCHEMA_FIX_SUMMARY.md
rm -f backend/FINAL_COMPLETION_REPORT.md
rm -f backend/PHASE1_CLEANUP_*.md
rm -f backend/REQUIREMENTS.md
rm -f backend/CONSTRAINTS.md
rm -f backend/LESSONS.md
rm -f backend/GLOBAL_RULES.md
rm -f backend/RQ_WORKERS.md
echo "✓ 文档备份已清理"

# 4. 清理日志文件
echo "清理日志文件..."
rm -f backend/*.log
rm -f backend/logs/*.log
rm -f frontend/*.log
echo "✓ 日志文件已清理"

# 5. 清理备份目录
echo "清理备份目录..."
rm -rf backend/.cleanup_backup
echo "✓ 备份目录已清理"

# 6. 清理系统文件
echo "清理系统文件..."
find . -name ".DS_Store" -delete
echo "✓ 系统文件已清理"

# 7. 清理构建产物
echo "清理构建产物..."
rm -rf frontend/dist
echo "✓ 构建产物已清理"

# 8. 清理空数据库文件
echo "清理空数据库..."
rm -f backend/data.db
rm -f backend/douyin_monitor.db
rm -f backend/data/douyin_monitor.db
rm -f data/douyin_monitor.db
echo "✓ 空数据库已清理"

echo ""
echo "清理完成！预计释放60-80M空间"
echo "保留的重要文件："
echo "- backend/data/db/monitor.db (主数据库)"
echo "- backend/venv (Python依赖)"
echo "- frontend/node_modules (Node依赖)"
