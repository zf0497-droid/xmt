"""
Phase 1 数据库字段清理迁移脚本

执行策略：
1. 第一阶段：标记字段为废弃（在代码中停止使用）
2. 观察期：2-4周，确认无功能异常
3. 第二阶段：执行本脚本删除字段

警告：执行前请确保已完成观察期，并备份数据库！

使用方法：
    python migrations/deprecate_llm_fields.py --dry-run  # 预览将要执行的操作
    python migrations/deprecate_llm_fields.py --execute  # 实际执行删除
"""

import asyncio
import argparse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.config import settings


MIGRATIONS = {
    "comments": [
        "intent_category",
        "intent_confidence",
        "intent_classified_at"
    ],
    "videos": [
        "content_score",
        "effect_metric",
        "effect_metric_name",
        "is_quality_work",
        "quality_reason",
        "quality_evaluated_at",
        "evaluation_status"
    ],
    "discovered_authors_old": [
        "demand_match_score",
        "content_alignment_score",
        "conversion_power_score",
        "viral_reproduction_score",
        "low_fan_viral_score",
        "engagement_quality_score",
        "update_activity_score",
        "negative_filter_score",
        "demand_match_label",
        "demand_match_reason",
        "intent_comment_ratio",
        "conversion_power_index",
        "intent_comment_summary",
        "quality_work_count",
        "quality_work_ratio",
        "avg_content_score",
        "avg_effect_metric",
        "quality_evaluated_at"
    ]
}


async def check_column_exists(conn, table: str, column: str) -> bool:
    """检查列是否存在"""
    result = await conn.execute(
        text(f"PRAGMA table_info({table})")
    )
    columns = [row[1] for row in result.fetchall()]
    return column in columns


async def drop_column_sqlite(conn, table: str, column: str):
    """SQLite删除列（需要重建表）"""
    # 1. 获取表结构
    result = await conn.execute(text(f"PRAGMA table_info({table})"))
    columns_info = result.fetchall()

    # 2. 过滤掉要删除的列
    remaining_columns = [col for col in columns_info if col[1] != column]

    if len(remaining_columns) == len(columns_info):
        print(f"  ⚠️  列 {table}.{column} 不存在，跳过")
        return

    # 3. 构建新表结构
    col_defs = []
    for col in remaining_columns:
        col_def = f"{col[1]} {col[2]}"
        if col[3]:  # NOT NULL
            col_def += " NOT NULL"
        if col[4] is not None:  # DEFAULT
            col_def += f" DEFAULT {col[4]}"
        if col[5]:  # PRIMARY KEY
            col_def += " PRIMARY KEY"
        col_defs.append(col_def)

    col_names = [col[1] for col in remaining_columns]

    # 4. 执行迁移
    await conn.execute(text(f"CREATE TABLE {table}_new ({', '.join(col_defs)})"))
    await conn.execute(text(f"INSERT INTO {table}_new SELECT {', '.join(col_names)} FROM {table}"))
    await conn.execute(text(f"DROP TABLE {table}"))
    await conn.execute(text(f"ALTER TABLE {table}_new RENAME TO {table}"))

    print(f"  ✅ 已删除列 {table}.{column}")


async def migrate(dry_run: bool = True):
    """执行迁移"""
    engine = create_async_engine(settings.database_url, echo=False)

    print("=" * 60)
    print("Phase 1: LLM字段清理迁移")
    print("=" * 60)
    print(f"模式: {'预览模式 (不会实际修改数据库)' if dry_run else '执行模式 (将实际删除字段)'}")
    print()

    async with engine.begin() as conn:
        for table, columns in MIGRATIONS.items():
            print(f"\n📋 表: {table}")
            print(f"   计划删除 {len(columns)} 个字段")

            for column in columns:
                exists = await check_column_exists(conn, table, column)

                if not exists:
                    print(f"  ⚠️  {column} - 不存在，跳过")
                    continue

                if dry_run:
                    print(f"  🔍 {column} - 将被删除")
                else:
                    try:
                        await drop_column_sqlite(conn, table, column)
                    except Exception as e:
                        print(f"  ❌ {column} - 删除失败: {e}")

    await engine.dispose()

    print("\n" + "=" * 60)
    if dry_run:
        print("✅ 预览完成。使用 --execute 参数执行实际删除。")
    else:
        print("✅ 迁移完成！")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="Phase 1 LLM字段清理迁移")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="实际执行删除（默认为预览模式）"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="预览模式（默认）"
    )

    args = parser.parse_args()

    if args.execute:
        print("\n⚠️  警告：即将执行实际的数据库字段删除操作！")
        print("⚠️  请确保已完成观察期并备份数据库！")
        confirm = input("\n输入 'YES' 确认继续: ")

        if confirm != "YES":
            print("❌ 已取消操作")
            return

        asyncio.run(migrate(dry_run=False))
    else:
        asyncio.run(migrate(dry_run=True))


if __name__ == "__main__":
    main()
