#!/usr/bin/env python3
"""Sync existing authors to discovered_authors table."""

import asyncio
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

from app.database import AsyncSessionLocal
from app.models.author import Author
from app.services.entity_ssot_service import sync_author_to_discovered
from sqlalchemy import select


async def sync_all_authors():
    """Sync all existing authors to discovered_authors."""
    async with AsyncSessionLocal() as db:
        # Get all authors
        result = await db.execute(select(Author))
        authors = result.scalars().all()

        print(f"Found {len(authors)} authors to sync")

        synced = 0
        failed = 0

        for author in authors:
            try:
                await sync_author_to_discovered(db, author.sec_uid)
                synced += 1
                if synced % 100 == 0:
                    print(f"Synced {synced}/{len(authors)}...")
            except Exception as e:
                print(f"Failed to sync {author.sec_uid}: {e}")
                failed += 1

        await db.commit()

        print(f"\n✅ Sync complete!")
        print(f"   Synced: {synced}")
        print(f"   Failed: {failed}")
        print(f"   Total: {len(authors)}")


if __name__ == "__main__":
    asyncio.run(sync_all_authors())
