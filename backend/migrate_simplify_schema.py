#!/usr/bin/env python3
"""
Database Schema Simplification Migration Script

This script implements the minimalist design approach:
- Merges authors and discovered_authors into one simplified table
- Removes all scoring and classification fields
- Keeps only essential API data + monitoring config
- Simplifies videos table
- Simplifies comments table
"""

import sqlite3
import os
from datetime import datetime

DB_PATH = "data/db/monitor.db"
BACKUP_PATH = f"data/db/monitor_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"

def backup_database():
    """Create a backup of the database before migration."""
    print(f"Creating backup: {BACKUP_PATH}")
    import shutil
    shutil.copy2(DB_PATH, BACKUP_PATH)
    print(f"✓ Backup created successfully")

def create_new_tables(conn):
    """Create new simplified table structures."""
    cursor = conn.cursor()

    print("\n=== Creating new table structures ===")

    # 1. Create new authors table
    print("Creating authors_new table...")
    cursor.execute("""
        CREATE TABLE authors_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sec_uid VARCHAR(255) UNIQUE NOT NULL,
            unique_id VARCHAR(255) DEFAULT '',

            nickname VARCHAR(255) DEFAULT '',
            avatar_url TEXT DEFAULT '',
            signature TEXT DEFAULT '',

            follower_count INTEGER DEFAULT 0,
            following_count INTEGER DEFAULT 0,
            aweme_count INTEGER DEFAULT 0,
            total_favorited INTEGER DEFAULT 0,

            is_monitoring BOOLEAN DEFAULT FALSE,
            check_interval_minutes INTEGER DEFAULT 60,
            last_check_at DATETIME,

            group_name VARCHAR(100) DEFAULT 'default',
            tags VARCHAR(500) DEFAULT '',

            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("CREATE UNIQUE INDEX idx_authors_sec_uid ON authors_new(sec_uid)")
    cursor.execute("CREATE INDEX idx_authors_monitoring ON authors_new(is_monitoring, last_check_at)")
    cursor.execute("CREATE INDEX idx_authors_follower ON authors_new(follower_count DESC)")
    cursor.execute("CREATE INDEX idx_authors_aweme ON authors_new(aweme_count DESC)")
    print("✓ authors_new created")

    # 2. Create new videos table
    print("Creating videos_new table...")
    cursor.execute("""
        CREATE TABLE videos_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            aweme_id VARCHAR(64) UNIQUE NOT NULL,
            author_id INTEGER NOT NULL,

            "desc" TEXT DEFAULT '',
            cover_url TEXT DEFAULT '',
            video_url TEXT DEFAULT '',
            duration INTEGER DEFAULT 0,

            digg_count INTEGER DEFAULT 0,
            comment_count INTEGER DEFAULT 0,
            share_count INTEGER DEFAULT 0,
            collect_count INTEGER DEFAULT 0,
            play_count INTEGER DEFAULT 0,

            transcript TEXT DEFAULT '',
            transcript_source VARCHAR(20) DEFAULT '',
            subtitle_url TEXT DEFAULT '',

            is_downloaded BOOLEAN DEFAULT FALSE,
            download_path VARCHAR(500) DEFAULT '',

            independent_monitor BOOLEAN DEFAULT FALSE,
            last_monitored_at DATETIME,

            publish_time DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (author_id) REFERENCES authors_new(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("CREATE UNIQUE INDEX idx_videos_aweme_id ON videos_new(aweme_id)")
    cursor.execute("CREATE INDEX idx_videos_author_time ON videos_new(author_id, publish_time DESC)")
    cursor.execute("CREATE INDEX idx_videos_digg ON videos_new(digg_count DESC)")
    cursor.execute("CREATE INDEX idx_videos_comment ON videos_new(comment_count DESC)")
    cursor.execute("CREATE INDEX idx_videos_share ON videos_new(share_count DESC)")
    cursor.execute("CREATE INDEX idx_videos_collect ON videos_new(collect_count DESC)")
    cursor.execute("CREATE INDEX idx_videos_publish ON videos_new(publish_time DESC)")
    print("✓ videos_new created")

    # 3. Create new comments table
    print("Creating comments_new table...")
    cursor.execute("""
        CREATE TABLE comments_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id INTEGER NOT NULL,
            aweme_id VARCHAR(64) NOT NULL,
            comment_id VARCHAR(64) UNIQUE NOT NULL,
            parent_comment_id VARCHAR(64),

            text TEXT DEFAULT '',

            user_nickname VARCHAR(200) DEFAULT '',
            user_sec_uid VARCHAR(200) DEFAULT '',

            digg_count INTEGER DEFAULT 0,
            reply_count INTEGER DEFAULT 0,

            create_time DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (video_id) REFERENCES videos_new(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("CREATE UNIQUE INDEX idx_comments_comment_id ON comments_new(comment_id)")
    cursor.execute("CREATE INDEX idx_comments_video_time ON comments_new(video_id, create_time DESC)")
    cursor.execute("CREATE INDEX idx_comments_parent ON comments_new(parent_comment_id)")
    cursor.execute("CREATE INDEX idx_comments_digg ON comments_new(digg_count DESC)")
    print("✓ comments_new created")

    conn.commit()

def migrate_authors(conn):
    """Migrate and merge authors and discovered_authors data."""
    cursor = conn.cursor()

    print("\n=== Migrating authors data ===")

    # Merge authors and discovered_authors
    cursor.execute("""
        INSERT INTO authors_new (
            sec_uid, unique_id, nickname, avatar_url, signature,
            follower_count, following_count, aweme_count, total_favorited,
            is_monitoring, check_interval_minutes, last_check_at,
            group_name, tags, created_at, updated_at
        )
        SELECT
            COALESCE(a.sec_uid, da.sec_uid),
            COALESCE(a.unique_id, ''),
            COALESCE(a.nickname, da.nickname, ''),
            COALESCE(a.avatar_url, da.avatar_url, ''),
            COALESCE(a.signature, ''),
            COALESCE(a.follower_count, da.follower_count, 0),
            COALESCE(a.following_count, 0),
            COALESCE(a.aweme_count, da.aweme_count, 0),
            COALESCE(a.total_favorited, da.total_favorited, 0),
            COALESCE(a.is_monitoring, 0),
            COALESCE(a.check_interval_minutes, 60),
            a.last_check_at,
            COALESCE(a.group_name, 'default'),
            COALESCE(a.tags, ''),
            COALESCE(a.created_at, da.first_seen_at, CURRENT_TIMESTAMP),
            COALESCE(a.updated_at, da.updated_at, CURRENT_TIMESTAMP)
        FROM authors a
        LEFT JOIN discovered_authors da ON a.sec_uid = da.sec_uid

        UNION

        SELECT
            da.sec_uid,
            '',
            COALESCE(da.nickname, ''),
            COALESCE(da.avatar_url, ''),
            '',
            COALESCE(da.follower_count, 0),
            0,
            COALESCE(da.aweme_count, 0),
            COALESCE(da.total_favorited, 0),
            0,
            60,
            NULL,
            'default',
            '',
            COALESCE(da.first_seen_at, CURRENT_TIMESTAMP),
            COALESCE(da.updated_at, CURRENT_TIMESTAMP)
        FROM discovered_authors da
        LEFT JOIN authors a ON da.sec_uid = a.sec_uid
        WHERE a.sec_uid IS NULL
    """)

    count = cursor.rowcount
    print(f"✓ Migrated {count} authors")
    conn.commit()

def migrate_videos(conn):
    """Migrate videos data with simplified schema."""
    cursor = conn.cursor()

    print("\n=== Migrating videos data ===")

    cursor.execute("""
        INSERT INTO videos_new (
            aweme_id, author_id, "desc", cover_url, video_url, duration,
            digg_count, comment_count, share_count, collect_count, play_count,
            transcript, transcript_source, subtitle_url,
            is_downloaded, download_path, independent_monitor, last_monitored_at,
            publish_time, created_at, updated_at
        )
        SELECT
            v.aweme_id,
            a_new.id,
            COALESCE(v."desc", ''),
            COALESCE(v.cover_url, ''),
            COALESCE(v.video_url, ''),
            COALESCE(v.duration, 0),
            COALESCE(v.digg_count, 0),
            COALESCE(v.comment_count, 0),
            COALESCE(v.share_count, 0),
            COALESCE(v.collect_count, 0),
            COALESCE(v.play_count, 0),
            COALESCE(v.transcript, ''),
            COALESCE(v.transcript_source, ''),
            COALESCE(v.subtitle_url, ''),
            COALESCE(v.is_downloaded, 0),
            COALESCE(v.download_path, ''),
            COALESCE(v.independent_monitor, 0),
            v.last_monitored_at,
            v.publish_time,
            COALESCE(v.created_at, CURRENT_TIMESTAMP),
            COALESCE(v.updated_at, CURRENT_TIMESTAMP)
        FROM videos v
        JOIN authors a_old ON v.author_id = a_old.id
        JOIN authors_new a_new ON a_new.sec_uid = a_old.sec_uid
    """)

    count = cursor.rowcount
    print(f"✓ Migrated {count} videos")
    conn.commit()

def migrate_comments(conn):
    """Migrate comments data with simplified schema."""
    cursor = conn.cursor()

    print("\n=== Migrating comments data ===")

    cursor.execute("""
        INSERT INTO comments_new (
            video_id, aweme_id, comment_id, parent_comment_id,
            text, user_nickname, user_sec_uid,
            digg_count, reply_count, create_time, created_at
        )
        SELECT
            v_new.id,
            c.aweme_id,
            c.comment_id,
            c.parent_comment_id,
            COALESCE(c.text, ''),
            COALESCE(c.user_nickname, ''),
            COALESCE(c.user_sec_uid, ''),
            COALESCE(c.digg_count, 0),
            COALESCE(c.reply_count, 0),
            c.create_time,
            COALESCE(c.created_at, CURRENT_TIMESTAMP)
        FROM comments c
        JOIN videos_new v_new ON v_new.aweme_id = c.aweme_id
    """)

    count = cursor.rowcount
    print(f"✓ Migrated {count} comments")
    conn.commit()

def switch_tables(conn):
    """Rename tables to switch to new schema."""
    cursor = conn.cursor()

    print("\n=== Switching tables ===")

    # Rename old tables
    cursor.execute("ALTER TABLE authors RENAME TO authors_old")
    cursor.execute("ALTER TABLE discovered_authors RENAME TO discovered_authors_old")
    cursor.execute("ALTER TABLE videos RENAME TO videos_old")
    cursor.execute("ALTER TABLE comments RENAME TO comments_old")
    print("✓ Old tables renamed")

    # Rename new tables
    cursor.execute("ALTER TABLE authors_new RENAME TO authors")
    cursor.execute("ALTER TABLE videos_new RENAME TO videos")
    cursor.execute("ALTER TABLE comments_new RENAME TO comments")
    print("✓ New tables activated")

    conn.commit()

def verify_migration(conn):
    """Verify data integrity after migration."""
    cursor = conn.cursor()

    print("\n=== Verifying migration ===")

    # Check record counts
    cursor.execute("SELECT COUNT(*) FROM authors")
    authors_count = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM authors_old")
    authors_old_count = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM discovered_authors_old")
    discovered_old_count = cursor.fetchone()[0]
    print(f"Authors: {authors_count} (old: {authors_old_count}, discovered: {discovered_old_count})")

    cursor.execute("SELECT COUNT(*) FROM videos")
    videos_count = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM videos_old")
    videos_old_count = cursor.fetchone()[0]
    print(f"Videos: {videos_count} (old: {videos_old_count})")

    cursor.execute("SELECT COUNT(*) FROM comments")
    comments_count = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM comments_old")
    comments_old_count = cursor.fetchone()[0]
    print(f"Comments: {comments_count} (old: {comments_old_count})")

    # Verify foreign keys
    cursor.execute("SELECT COUNT(*) FROM videos WHERE author_id NOT IN (SELECT id FROM authors)")
    orphan_videos = cursor.fetchone()[0]
    print(f"Orphan videos: {orphan_videos}")

    cursor.execute("SELECT COUNT(*) FROM comments WHERE video_id NOT IN (SELECT id FROM videos)")
    orphan_comments = cursor.fetchone()[0]
    print(f"Orphan comments: {orphan_comments}")

    if orphan_videos > 0 or orphan_comments > 0:
        print("⚠ Warning: Found orphan records!")
    else:
        print("✓ All foreign keys valid")

def main():
    """Main migration execution."""
    print("=" * 60)
    print("Database Schema Simplification Migration")
    print("=" * 60)

    # Backup
    backup_database()

    # Connect to database
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = OFF")

    try:
        # Execute migration steps
        create_new_tables(conn)
        migrate_authors(conn)
        migrate_videos(conn)
        migrate_comments(conn)
        switch_tables(conn)
        verify_migration(conn)

        print("\n" + "=" * 60)
        print("✓ Migration completed successfully!")
        print("=" * 60)
        print(f"\nBackup saved at: {BACKUP_PATH}")
        print("\nTo rollback, run:")
        print(f"  cp {BACKUP_PATH} {DB_PATH}")

    except Exception as e:
        print(f"\n✗ Migration failed: {e}")
        print("Rolling back...")
        conn.rollback()
        raise
    finally:
        conn.close()

if __name__ == "__main__":
    main()

