"""One-time migration: SQLite → PostgreSQL.

Handles SQLite integer→PG boolean conversion and PG reserved word quoting.
"""

import sqlite3
import psycopg2

SQLITE_PATH = "backend/data/db/monitor.db"
PG_DSN = "postgresql://monitor:monitor123@localhost:5432/douyin_monitor"

# PG reserved words that need quoting when used as column names
PG_RESERVED = {"desc", "order", "group", "select", "table", "column", "index",
               "user", "check", "default", "constraint", "references", "primary",
               "key", "like", "in", "limit", "offset", "create", "drop", "alter"}

# Tables in dependency order
TABLES = [
    "authors",
    "videos",
    "comments",
    "discovered_authors",
    "search_keywords",
    "search_snapshots",
    "search_results",
    "recommendations",
    "notifications",
    "cookie_pool",
    "benchmark_configs",
    "intention_configs",
    "seo_keyword_entries",
    "download_tasks",
    "metrics_history",
    "follower_snapshots",
    "author_groups",
    "content_performance",
    "pipeline_configs",
    "pipeline_runs",
    "topic_selections",
    "sync_tasks",
    "arq_task_progress",
]


def quote_col(col):
    """Quote column name if it's a PG reserved word."""
    if col.lower() in PG_RESERVED:
        return f'"{col}"'
    return col


def get_pg_column_info(pg_cur, table):
    pg_cur.execute(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_name = %s ORDER BY ordinal_position",
        (table,),
    )
    return {row[0]: row[1] for row in pg_cur.fetchall()}


def get_sqlite_columns(sqlite_cur, table):
    sqlite_cur.execute(f"PRAGMA table_info({table})")
    return [row[1] for row in sqlite_cur.fetchall()]


def convert_row(row, common_cols, pg_types):
    result = []
    for val, col in zip(row, common_cols):
        if pg_types.get(col) == "boolean" and val is not None:
            val = bool(val)
        result.append(val)
    return tuple(result)


def migrate_table(sqlite_cur, pg_cur, pg_conn, table):
    pg_col_info = get_pg_column_info(pg_cur, table)
    sqlite_cols = get_sqlite_columns(sqlite_cur, table)

    common_cols = [c for c in sqlite_cols if c in pg_col_info]
    if not common_cols:
        return 0

    # Quote reserved words in column list for PG SQL
    quoted_cols = ", ".join(quote_col(c) for c in common_cols)
    # Unquoted for SQLite (SQLite doesn't care)
    sqlite_col_list = ", ".join(f'"{c}"' for c in common_cols)
    placeholders = ", ".join(["%s"] * len(common_cols))

    sqlite_cur.execute(f"SELECT {sqlite_col_list} FROM {table}")
    rows = sqlite_cur.fetchall()

    if not rows:
        return 0

    insert_sql = (
        f"INSERT INTO {table} ({quoted_cols}) VALUES ({placeholders}) "
        f"ON CONFLICT DO NOTHING"
    )

    inserted = 0
    errors = 0

    for row in rows:
        converted = convert_row(row, common_cols, pg_col_info)
        try:
            pg_cur.execute(insert_sql, converted)
            inserted += 1
        except Exception as e:
            pg_conn.rollback()
            errors += 1
            if errors == 1:
                print(f"\n    First error: {str(e)[:120]}", end="")

    pg_conn.commit()

    if errors > 0:
        print(f" ({errors} errors)", end="")
    return inserted


def reset_sequence(pg_cur, table):
    try:
        pg_cur.execute(
            f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
            f"COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)"
        )
    except Exception:
        pass


def main():
    print(f"SQLite: {SQLITE_PATH}")
    sqlite_conn = sqlite3.connect(SQLITE_PATH)
    sqlite_cur = sqlite_conn.cursor()

    print(f"PostgreSQL: connecting...")
    pg_conn = psycopg2.connect(PG_DSN)
    pg_cur = pg_conn.cursor()

    total = 0
    for table in TABLES:
        # Check existing count in PG first
        pg_cur.execute(f"SELECT COUNT(*) FROM {table}")
        pg_count = pg_cur.fetchone()[0]

        sqlite_cur.execute(f"SELECT COUNT(*) FROM {table}")
        count = sqlite_cur.fetchone()[0]
        if count == 0:
            continue

        if pg_count >= count:
            print(f"  {table}: already has {pg_count} rows, skip")
            continue

        print(f"  {table}: {count} rows ... ", end="", flush=True)

        try:
            inserted = migrate_table(sqlite_cur, pg_cur, pg_conn, table)
            pg_conn.commit()
            reset_sequence(pg_cur, table)
            pg_conn.commit()
            print(f"OK ({inserted})")
            total += inserted
        except Exception as e:
            pg_conn.rollback()
            print(f"FAIL: {e}")

    print(f"\nTotal: {total} rows migrated")
    sqlite_conn.close()
    pg_conn.close()


if __name__ == "__main__":
    main()
