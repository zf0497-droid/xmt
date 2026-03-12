#!/usr/bin/env python3
"""Test database queries with updated models."""

import asyncio
from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.author import Author
from app.models.video import Video
from app.models.comment import Comment

async def test_queries():
    async with AsyncSessionLocal() as session:
        # Test authors
        result = await session.execute(select(Author).limit(5))
        authors = result.scalars().all()
        print(f"✓ Authors: {len(authors)} records")
        if authors:
            print(f"  Sample: {authors[0].nickname} ({authors[0].sec_uid})")

        # Test videos
        result = await session.execute(select(Video).limit(5))
        videos = result.scalars().all()
        print(f"✓ Videos: {len(videos)} records")
        if videos:
            print(f"  Sample: {videos[0].aweme_id}")

        # Test comments
        result = await session.execute(select(Comment).limit(5))
        comments = result.scalars().all()
        print(f"✓ Comments: {len(comments)} records")
        if comments:
            print(f"  Sample: {comments[0].comment_id}")

if __name__ == "__main__":
    asyncio.run(test_queries())
