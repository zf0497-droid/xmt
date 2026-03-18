# 抖音监控系统 — 项目规则

## 技术栈
- 后端：FastAPI + SQLite (`data/db/monitor.db`) + ARQ队列 + Redis
- 前端：React + TypeScript + Tailwind CSS + shadcn/ui
- 容器：docker-compose（backend + frontend + redis）

## 项目约定
- 后端API统一前缀 `/api/`
- 数据库操作用SQLAlchemy ORM，不写裸SQL
- 前端组件放 `src/components/`，页面放 `src/pages/`
- 新API必须有对应的前端调用

## 数据库关键信息
- 1567 博主，466个 aweme_count/follower_count = 0
- 31,111 视频，22,509个有评论数但从未采集
- Author表关键字段：`group_name`, `is_monitoring`, `search_discovered`, `created_at`
- Video表关键字段：`comment_count`, `comments_fetched_at`, `publish_time`

## 已完成的重要改动
- ARQ队列系统（arq_tasks.py + sync.py）
- 回填端点（backfill/stats, backfill/authors, backfill/comments）
- SyncTaskPanel 回填策略面板

## 记忆文件
- `.claude/memory/ARCHITECTURE.md` — 系统架构
- `.claude/memory/DECISIONS.md` — 技术决策
- `.claude/memory/PITFALLS.md` — 踩过的坑
- `.claude/memory/CURRENT.md` — 当前进度
