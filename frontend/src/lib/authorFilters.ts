import type { AuthorFilters } from "@/components/author/AuthorFilterBar"

export function applyAuthorFilters(authors: any[], filters: AuthorFilters): any[] {
  return authors.filter((author) => {
    // Account Age Filter
    if (filters.accountAge) {
      const now = Date.now()
      const createdAt = new Date(author.created_at).getTime()
      const ageMs = now - createdAt
      const ageDays = ageMs / (1000 * 60 * 60 * 24)

      const ranges: Record<string, number> = {
        "24h": 1,
        "3d": 3,
        "7d": 7,
        "15d": 15,
        "30d": 30,
        "60d": 60,
        "90d": 90,
      }

      if (ageDays > ranges[filters.accountAge]) return false
    }

    // Follower Range Filter
    if (filters.followerRange) {
      const followers = author.follower_count || 0
      const ranges: Record<string, [number, number]> = {
        "<1k": [0, 999],
        "1k-3k": [1000, 2999],
        "3k-5k": [3000, 4999],
        "5k-10k": [5000, 9999],
        ">10k": [10000, Infinity],
      }
      const [min, max] = ranges[filters.followerRange]
      if (followers < min || followers > max) return false
    }

    // Duration Range Filter (average video duration)
    if (filters.durationRange) {
      const duration = author.avg_duration || 0
      const ranges: Record<string, [number, number]> = {
        "<15": [0, 14],
        "15-30": [15, 29],
        "30-60": [30, 59],
        ">60": [60, Infinity],
      }
      const [min, max] = ranges[filters.durationRange]
      if (duration < min || duration > max) return false
    }

    // Location Filter
    if (filters.location) {
      const location = author.location || ""
      if (!location.toLowerCase().includes(filters.location.toLowerCase())) return false
    }

    return true
  })
}

export function sortAuthors(authors: any[], field: string, order: "asc" | "desc"): any[] {
  const sorted = [...authors].sort((a, b) => {
    let aVal: any
    let bVal: any

    switch (field) {
      case "follower_count":
        aVal = a.follower_count || 0
        bVal = b.follower_count || 0
        break
      case "follower_growth_yesterday":
        aVal = a.follower_growth_yesterday || 0
        bVal = b.follower_growth_yesterday || 0
        break
      case "like_follower_ratio":
        aVal = a.like_follower_ratio || 0
        bVal = b.like_follower_ratio || 0
        break
      case "avg_engagement_rate":
        aVal = a.avg_engagement_rate || 0
        bVal = b.avg_engagement_rate || 0
        break
      case "avg_intent_count":
        aVal = a.avg_intent_count || 0
        bVal = b.avg_intent_count || 0
        break
      case "intent_work_rate":
        aVal = a.intent_work_rate || 0
        bVal = b.intent_work_rate || 0
        break
      case "publish_frequency":
        aVal = a.publish_frequency || 0
        bVal = b.publish_frequency || 0
        break
      case "aweme_count":
        aVal = a.aweme_count || 0
        bVal = b.aweme_count || 0
        break
      case "account_age":
        aVal = new Date(a.created_at).getTime()
        bVal = new Date(b.created_at).getTime()
        break
      default:
        return 0
    }

    if (aVal < bVal) return order === "asc" ? -1 : 1
    if (aVal > bVal) return order === "asc" ? 1 : -1
    return 0
  })

  return sorted
}
