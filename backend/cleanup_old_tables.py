#!/usr/bin/env python3
"""Clean up old tables after migration."""

import sqlite3

DB_PATH = "data/db/monitor.db"

def cleanup_old_tables():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    print("=== Cleaning up old tables ===")

    tables_to_drop = [
        "authors_old",
        "discovered_authors_old",
        "videos_old",
        "comments_old",
    ]

    for table in tables_to_drop:
        try:
            cursor.execute(f"DROP TABLE IF EXISTS {table}")
            print(f"✓ Dropped {table}")
        except Exception as e:
            print(f"✗ Failed to drop {table}: {e}")

    conn.commit()
    conn.close()
    print("\n✓ Cleanup completed")

if __name__ == "__main__":
    cleanup_old_tables()
