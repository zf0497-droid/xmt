"""Add search discovery tracking fields to authors table.

This migration adds fields to track authors discovered through search:
- search_discovered: Boolean flag to mark search-discovered authors
- first_seen_at: When the author was first seen in search results
- last_seen_at: When the author was last seen in search results
"""

import sqlite3
import sys
from pathlib import Path

# Add parent directory to path to import config
sys.path.insert(0, str(Path(__file__).parent.parent))
from app.config import settings


def migrate():
    """Add search discovery tracking fields to authors table."""
    db_path = settings.database_url.replace("sqlite+aiosqlite:///", "")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        # Check if columns already exist
        cursor.execute("PRAGMA table_info(authors)")
        columns = {row[1] for row in cursor.fetchall()}

        # Add search_discovered column
        if "search_discovered" not in columns:
            print("Adding search_discovered column...")
            cursor.execute("""
                ALTER TABLE authors
                ADD COLUMN search_discovered BOOLEAN DEFAULT 0
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_authors_search_discovered
                ON authors(search_discovered)
            """)
            print("✓ Added search_discovered column and index")

        # Add first_seen_at column
        if "first_seen_at" not in columns:
            print("Adding first_seen_at column...")
            cursor.execute("""
                ALTER TABLE authors
                ADD COLUMN first_seen_at DATETIME
            """)
            print("✓ Added first_seen_at column")

        # Add last_seen_at column
        if "last_seen_at" not in columns:
            print("Adding last_seen_at column...")
            cursor.execute("""
                ALTER TABLE authors
                ADD COLUMN last_seen_at DATETIME
            """)
            print("✓ Added last_seen_at column")

        conn.commit()
        print("\n✅ Migration completed successfully!")

    except Exception as e:
        conn.rollback()
        print(f"\n❌ Migration failed: {e}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate()
