"""Field mapping configuration for author data synchronization.

Defines the mapping between authors table and discovered_authors table.
"""

# 基础字段映射：authors -> discovered_authors
AUTHOR_TO_DISCOVERED_BASIC_FIELDS = {
    "sec_uid": "sec_uid",
    "nickname": "nickname",
    "avatar_url": "avatar_url",
    "follower_count": "follower_count",
    "total_favorited": "total_favorited",
    "aweme_count": "aweme_count",
    "industry": "industry",
}

# 统计字段映射
AUTHOR_TO_DISCOVERED_STATS_FIELDS = {
    "is_monitoring": "is_monitored",
}
