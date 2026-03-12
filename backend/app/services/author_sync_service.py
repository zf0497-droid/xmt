"""Sync authors to discovered_authors."""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.author import Author
from app.models.discovered_author import DiscoveredAuthor


async def sync_author_to_discovered(db: AsyncSession, sec_uid: str):
    """Sync single author to discovered_authors."""
    result = await db.execute(select(Author).where(Author.sec_uid == sec_uid))
    author = result.scalar_one_or_none()
    if not author:
        return

    result = await db.execute(select(DiscoveredAuthor).where(DiscoveredAuthor.sec_uid == sec_uid))
    discovered = result.scalar_one_or_none()

    if discovered:
        discovered.nickname = author.nickname
        discovered.avatar_url = author.avatar_url
        discovered.follower_count = author.follower_count
        discovered.following_count = author.following_count
        discovered.aweme_count = author.aweme_count
        discovered.total_favorited = author.total_favorited
        discovered.signature = author.signature
        discovered.unique_id = author.unique_id
    else:
        discovered = DiscoveredAuthor(
            sec_uid=author.sec_uid,
            nickname=author.nickname,
            avatar_url=author.avatar_url,
            follower_count=author.follower_count,
            following_count=author.following_count,
            aweme_count=author.aweme_count,
            total_favorited=author.total_favorited,
            signature=author.signature,
            unique_id=author.unique_id
        )
        db.add(discovered)

    await db.commit()
