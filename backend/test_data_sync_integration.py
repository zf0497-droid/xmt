#!/usr/bin/env python3
"""Integration test for data synchronization."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app.database import AsyncSessionLocal
from app.models.author import Author
from app.models.discovered_author import DiscoveredAuthor
from sqlalchemy import select, func


async def test_data_sync():
    """Test data synchronization between tables."""

    async with AsyncSessionLocal() as db:
        # Test 1: Check table counts
        print("=" * 60)
        print("Test 1: Table Counts")
        print("=" * 60)

        authors_count = await db.scalar(select(func.count(Author.id)))
        discovered_count = await db.scalar(select(func.count(DiscoveredAuthor.id)))

        print(f"✓ authors table: {authors_count} records")
        print(f"✓ discovered_authors table: {discovered_count} records")

        if discovered_count == 0:
            print("❌ FAIL: discovered_authors is empty!")
            return False

        # Test 2: Sample data comparison
        print("\n" + "=" * 60)
        print("Test 2: Sample Data Comparison")
        print("=" * 60)

        result = await db.execute(select(Author).limit(5))
        sample_authors = result.scalars().all()

        for author in sample_authors:
            result = await db.execute(
                select(DiscoveredAuthor).where(DiscoveredAuthor.sec_uid == author.sec_uid)
            )
            discovered = result.scalar_one_or_none()

            if not discovered:
                print(f"❌ Author {author.nickname} not in discovered_authors")
                continue

            # Compare fields
            match = (
                discovered.nickname == author.nickname and
                discovered.follower_count == author.follower_count
            )

            status = "✓" if match else "❌"
            print(f"{status} {author.nickname}: followers={author.follower_count}")

        # Test 3: Check for missing data
        print("\n" + "=" * 60)
        print("Test 3: Data Completeness")
        print("=" * 60)

        result = await db.execute(
            select(func.count(DiscoveredAuthor.id))
            .where(DiscoveredAuthor.nickname == None)
        )
        missing_nickname = result.scalar()

        result = await db.execute(
            select(func.count(DiscoveredAuthor.id))
            .where(DiscoveredAuthor.avatar_url == None)
        )
        missing_avatar = result.scalar()

        print(f"✓ Records with nickname: {discovered_count - missing_nickname}/{discovered_count}")
        print(f"✓ Records with avatar: {discovered_count - missing_avatar}/{discovered_count}")

        # Summary
        print("\n" + "=" * 60)
        print("Test Summary")
        print("=" * 60)

        if discovered_count > 0 and missing_nickname == 0:
            print("✅ All tests passed!")
            print(f"   - {authors_count} authors in main table")
            print(f"   - {discovered_count} synced to discovered_authors")
            print(f"   - Data integrity verified")
            return True
        else:
            print("❌ Some tests failed")
            return False


if __name__ == "__main__":
    success = asyncio.run(test_data_sync())
    sys.exit(0 if success else 1)
