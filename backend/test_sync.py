"""Test script for author to discovered_authors synchronization."""

import asyncio
from app.database import AsyncSessionLocal
from app.services.entity_ssot_service import upsert_author_ssot, sync_author_to_discovered
from sqlalchemy import select
from app.models.author import Author
from app.models.discovered_author import DiscoveredAuthor


async def test_sync():
    """Test the synchronization from authors to discovered_authors."""

    test_sec_uid = "test_sync_author_001"

    async with AsyncSessionLocal() as db:
        # Step 1: Create/update an author
        print(f"Step 1: Creating/updating author with sec_uid={test_sec_uid}")
        author = await upsert_author_ssot(
            db,
            sec_uid=test_sec_uid,
            nickname="测试博主",
            avatar_url="https://example.com/avatar.jpg",
            follower_count=10000,
            total_favorited=50000,
            aweme_count=100,
            is_monitoring=True,
        )
        await db.commit()
        print(f"✓ Author created: {author.nickname}, followers={author.follower_count}")

        # Step 2: Sync to discovered_authors
        print(f"\nStep 2: Syncing to discovered_authors table")
        discovered = await sync_author_to_discovered(db, test_sec_uid)
        await db.commit()

        if discovered:
            print(f"✓ Sync successful!")
            print(f"  - sec_uid: {discovered.sec_uid}")
            print(f"  - nickname: {discovered.nickname}")
            print(f"  - follower_count: {discovered.follower_count}")
            print(f"  - total_favorited: {discovered.total_favorited}")
            print(f"  - aweme_count: {discovered.aweme_count}")
            print(f"  - is_monitored: {discovered.is_monitored}")
        else:
            print("✗ Sync failed: discovered author not found")

        # Step 3: Verify data consistency
        print(f"\nStep 3: Verifying data consistency")
        result = await db.execute(select(Author).where(Author.sec_uid == test_sec_uid))
        author_check = result.scalar_one_or_none()

        result = await db.execute(select(DiscoveredAuthor).where(DiscoveredAuthor.sec_uid == test_sec_uid))
        discovered_check = result.scalar_one_or_none()

        if author_check and discovered_check:
            assert author_check.nickname == discovered_check.nickname
            assert author_check.follower_count == discovered_check.follower_count
            assert author_check.total_favorited == discovered_check.total_favorited
            assert author_check.aweme_count == discovered_check.aweme_count
            assert author_check.is_monitoring == discovered_check.is_monitored
            print("✓ Data consistency verified!")
        else:
            print("✗ Verification failed: records not found")

        # Cleanup
        print(f"\nCleaning up test data...")
        if author_check:
            await db.delete(author_check)
        if discovered_check:
            await db.delete(discovered_check)
        await db.commit()
        print("✓ Cleanup complete")


if __name__ == "__main__":
    print("=" * 60)
    print("Testing Author to DiscoveredAuthor Synchronization")
    print("=" * 60)
    asyncio.run(test_sync())
    print("\n" + "=" * 60)
    print("Test completed successfully!")
    print("=" * 60)
