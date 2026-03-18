"""一次性脚本：把 SQLite 数据导入 PostgreSQL。

用法：
  1. 确保 PostgreSQL 已运行且表已创建（先启动一次 backend）
  2. python migrate_sqlite_to_pg.py

环境变量：
  SQLITE_PATH: SQLite 文件路径（默认 data/db/monitor.db）
  DATABASE_URL: PostgreSQL 连接串（默认读 config）
"""

import asyncio
import os
import sys
import logging
import aiosqlite
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import text

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

SQLITE_PATH = os.environ.get("SQLITE_PATH", "data/db/monitor.db")
PG_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://monitor:monitor123@localhost:5432/douyin_monitor",
)

# 需要迁移的表（按依赖顺序）
TABLES = [
    "authors",
    "videos",
    "comments",
    "metrics_history",
    "notifications",
    "download_tasks",
    "topic_selections",
    "search_keywords",
    "search_snapshots",
    "search_results",
    "discovered_authors",
    "benchmark_configs",
    "recommendations",
    "seo_keyword_entries",
    "intention_configs",
    "pipeline_configs",
    "pipeline_runs",
    "content_performances",
    "cookie_pool",
    "follower_snapshots",
    "sync_tasks",
    "arq_task_progress",
]


async def get_sqlite_tables(sqlite_db) -> list[str]:
    """获取 SQLite 中实际存在的表。"""
    cursor = await sqlite_db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )
    rows = await cursor.fetchall()
    return [row[0] for row in rows]


async def get_columns(sqlite_db, table: str) -> list[str]:
    """获取表的列名。"""
    cursor = await sqlite_db.execute(f"PRAGMA table_info({table})")
    rows = await cursor.fetchall()
    return [row[1] for row in rows]


async def migrate_table(sqlite_db, pg_engine, table: str, pg_columns: set[str]):
    """迁移单个表的数据。"""
    try:
        sqlite_columns = await get_columns(sqlite_db, table)
    except Exception:
        logger.warning(f"  跳过 {table}：SQLite 中不存在")
        return 0

    # 只迁移两边都有的列
    common_columns = [c for c in sqlite_columns if c in pg_columns]
    if not common_columns:
        logger.warning(f"  跳过 {table}：无共同列")
        return 0

    cursor = await sqlite_db.execute(f"SELECT {','.join(common_columns)} FROM {table}")
    rows = await cursor.fetchall()

    if not rows:
        logger.info(f"  {table}: 0 行（空表）")
        return 0

    # 批量插入 PG
    cols_str = ", ".join(common_columns)
    placeholders = ", ".join(f":{c}" for c in common_columns)
    insert_sql = f"INSERT INTO {table} ({cols_str}) VALUES ({placeholders}) ON CONFLICT DO NOTHING"

    batch_size = 500
    total = 0
    async with pg_engine.begin() as conn:
        for i in range(0, len(rows), batch_size):
            batch = rows[i:i + batch_size]
            params = [dict(zip(common_columns, row)) for row in batch]
            await conn.execute(text(insert_sql), params)
            total += len(batch)

    logger.info(f"  {table}: {total} 行已迁移")
    return total


async def get_pg_columns(pg_engine, table: str) -> set[str]:
    """获取 PG 表的列名。"""
    async with pg_engine.connect() as conn:
        result = await conn.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name = :table"
        ), {"table": table})
        return {row[0] for row in result.fetchall()}


async def reset_sequences(pg_engine, table: str):
    """重置 PG 自增序列到最大 id + 1。"""
    async with pg_engine.begin() as conn:
        try:
            result = await conn.execute(text(f"SELECT MAX(id) FROM {table}"))
            max_id = result.scalar()
            if max_id:
                seq_name = f"{table}_id_seq"
                await conn.execute(text(f"SELECT setval('{seq_name}', {max_id})"))
        except Exception:
            pass  # 表可能没有 id 列或 sequence


async def main():
    if not os.path.exists(SQLITE_PATH):
        logger.error(f"SQLite 文件不存在: {SQLITE_PATH}")
        sys.exit(1)

    logger.info(f"SQLite: {SQLITE_PATH}")
    logger.info(f"PostgreSQL: {PG_URL}")

    pg_engine = create_async_engine(PG_URL)

    async with aiosqlite.connect(SQLITE_PATH) as sqlite_db:
        existing_tables = await get_sqlite_tables(sqlite_db)
        logger.info(f"SQLite 中有 {len(existing_tables)} 个表: {existing_tables}")

        total_rows = 0
        for table in TABLES:
            if table not in existing_tables:
                logger.info(f"  跳过 {table}：SQLite 中不存在")
                continue

            try:
                pg_cols = await get_pg_columns(pg_engine, table)
                if not pg_cols:
                    logger.warning(f"  跳过 {table}：PG 中不存在（需先启动 backend 建表）")
                    continue
                count = await migrate_table(sqlite_db, pg_engine, table, pg_cols)
                total_rows += count

                # 重置自增序列
                await reset_sequences(pg_engine, table)
            except Exception as e:
                logger.error(f"  {table} 迁移失败: {e}")

        logger.info(f"\n迁移完成！共迁移 {total_rows} 行数据")

    await pg_engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
