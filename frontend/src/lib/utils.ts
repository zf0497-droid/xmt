import { type ClassValue, clsx } from "clsx"
import { twMerge } from "tailwind-merge"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

/**
 * Parse a datetime string from the backend as UTC.
 * Backend stores datetime.utcnow() but serializes without 'Z' suffix,
 * so JavaScript new Date() would wrongly treat it as local time.
 * This helper ensures proper UTC → local conversion.
 */
export function parseUTC(dateStr: string): Date {
  if (!dateStr) return new Date(NaN)
  // If already has timezone info, parse as-is
  if (dateStr.endsWith("Z") || dateStr.includes("+") || /T\d{2}:\d{2}:\d{2}.*[+-]\d{2}/.test(dateStr)) {
    return new Date(dateStr)
  }
  // Append 'Z' to tell JS this is UTC
  return new Date(dateStr + "Z")
}

export function formatCount(count: number): string {
  if (count >= 100_000_000) return `${(count / 100_000_000).toFixed(1)}亿`
  if (count >= 10_000) return `${(count / 10_000).toFixed(1)}w`
  if (count >= 1000) return `${(count / 1000).toFixed(1)}k`
  return String(count)
}

export function formatDate(dateStr: string | null): string {
  if (!dateStr) return "-"
  const d = parseUTC(dateStr)
  return d.toLocaleDateString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  })
}

export function viralLevelLabel(level: string): string {
  const map: Record<string, string> = {
    super_viral: "超级爆款",
    viral: "爆款",
    hot: "热门",
    rising: "上升",
    normal: "普通",
  }
  return map[level] || level
}

export function viralLevelColor(level: string): string {
  const map: Record<string, string> = {
    super_viral: "text-rose-400",
    viral: "text-orange-400",
    hot: "text-yellow-400",
    rising: "text-green-400",
    normal: "text-zinc-500",
  }
  return map[level] || "text-zinc-500"
}

// Topic selection status helpers
export function topicStatusLabel(status: string): string {
  const map: Record<string, string> = {
    saved: "已收藏",
    selected: "已选用",
    in_progress: "制作中",
    completed: "已完成",
  }
  return map[status] || status
}

export function topicStatusColor(status: string): string {
  const map: Record<string, string> = {
    saved: "bg-yellow-500 text-black",
    selected: "bg-blue-500 text-white",
    in_progress: "bg-orange-500 text-white",
    completed: "bg-green-500 text-white",
  }
  return map[status] || "bg-zinc-500 text-white"
}

export function topicNextStatus(current: string): string | null {
  const flow: Record<string, string> = {
    saved: "selected",
    selected: "in_progress",
    in_progress: "completed",
  }
  return flow[current] || null
}

export function topicNextActionLabel(current: string): string | null {
  const map: Record<string, string> = {
    saved: "选用",
    selected: "开始制作",
    in_progress: "标记完成",
  }
  return map[current] || null
}

/**
 * Determine the "newness" of a video based on its publish_time.
 * Returns: "today" | "yesterday" | null
 *
 * - "today": published today (same calendar day)
 * - "yesterday": published yesterday
 * - null: older or unknown
 */
export function videoNewness(publishTime: string | null | undefined): "today" | "yesterday" | null {
  if (!publishTime) return null
  const pub = parseUTC(publishTime)
  const now = new Date()

  // Compare calendar dates in local timezone
  const pubDate = new Date(pub.getFullYear(), pub.getMonth(), pub.getDate())
  const todayDate = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const diffDays = Math.floor((todayDate.getTime() - pubDate.getTime()) / (86400 * 1000))

  if (diffDays === 0) return "today"
  if (diffDays === 1) return "yesterday"
  return null
}
