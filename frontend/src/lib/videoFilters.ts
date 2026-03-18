import type { SortField, SortOrder, VideoFilters } from "@/components/video/VideoFilterBar"

export interface VideoItem {
  id?: number
  aweme_id?: string
  digg_count?: number
  comment_count?: number
  share_count?: number
  collect_count?: number
  publish_time?: string
  duration?: number
  author?: {
    follower_count?: number
  }
  intent_comment_count?: number
  location?: string
}

export function applyVideoFilters(items: VideoItem[], filters: VideoFilters): VideoItem[] {
  let filtered = [...items]

  // Time range filter
  if (filters.timeRange) {
    const now = Date.now()
    const ranges: Record<string, number> = {
      "24h": 24 * 60 * 60 * 1000,
      "3d": 3 * 24 * 60 * 60 * 1000,
      "7d": 7 * 24 * 60 * 60 * 1000,
      "15d": 15 * 24 * 60 * 60 * 1000,
      "30d": 30 * 24 * 60 * 60 * 1000,
      "60d": 60 * 24 * 60 * 60 * 1000,
      "90d": 90 * 24 * 60 * 60 * 1000,
    }
    const range = ranges[filters.timeRange]
    if (range) {
      filtered = filtered.filter(item => {
        if (!item.publish_time) return true
        const publishTime = new Date(item.publish_time).getTime()
        return now - publishTime <= range
      })
    }
  }

  // Follower range filter
  if (filters.followerRange) {
    filtered = filtered.filter(item => {
      const followers = item.author?.follower_count || 0
      switch (filters.followerRange) {
        case "<1k": return followers < 1000
        case "1k-3k": return followers >= 1000 && followers < 3000
        case "3k-5k": return followers >= 3000 && followers < 5000
        case "5k-10k": return followers >= 5000 && followers < 10000
        case ">10k": return followers >= 10000
        default: return true
      }
    })
  }

  // Duration range filter
  if (filters.durationRange) {
    filtered = filtered.filter(item => {
      const duration = item.duration || 0
      switch (filters.durationRange) {
        case "<15": return duration < 15
        case "15-30": return duration >= 15 && duration < 30
        case "30-60": return duration >= 30 && duration < 60
        case ">60": return duration >= 60
        default: return true
      }
    })
  }

  // Location filter
  if (filters.location) {
    const loc = filters.location.toLowerCase()
    filtered = filtered.filter(item =>
      item.location?.toLowerCase().includes(loc)
    )
  }

  return filtered
}

export function sortVideos(items: VideoItem[], field: SortField, order: SortOrder): VideoItem[] {
  const sorted = [...items]

  sorted.sort((a, b) => {
    let aVal = 0
    let bVal = 0

    switch (field) {
      case "intent_count":
        aVal = a.intent_comment_count || 0
        bVal = b.intent_comment_count || 0
        break
      case "intent_rate":
        const aTotal = (a.digg_count || 0) + (a.comment_count || 0) + (a.share_count || 0) + (a.collect_count || 0)
        const bTotal = (b.digg_count || 0) + (b.comment_count || 0) + (b.share_count || 0) + (b.collect_count || 0)
        aVal = aTotal > 0 ? ((a.intent_comment_count || 0) / aTotal) * 100 : 0
        bVal = bTotal > 0 ? ((b.intent_comment_count || 0) / bTotal) * 100 : 0
        break
      case "engagement":
        aVal = (a.digg_count || 0) + (a.comment_count || 0) + (a.share_count || 0) + (a.collect_count || 0)
        bVal = (b.digg_count || 0) + (b.comment_count || 0) + (b.share_count || 0) + (b.collect_count || 0)
        break
      case "digg_count":
        aVal = a.digg_count || 0
        bVal = b.digg_count || 0
        break
      case "comment_count":
        aVal = a.comment_count || 0
        bVal = b.comment_count || 0
        break
      case "collect_count":
        aVal = a.collect_count || 0
        bVal = b.collect_count || 0
        break
      case "share_count":
        aVal = a.share_count || 0
        bVal = b.share_count || 0
        break
      case "publish_time":
        aVal = a.publish_time ? new Date(a.publish_time).getTime() : 0
        bVal = b.publish_time ? new Date(b.publish_time).getTime() : 0
        break
    }

    return order === "desc" ? bVal - aVal : aVal - bVal
  })

  return sorted
}
