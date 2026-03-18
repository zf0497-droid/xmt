import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "react-router-dom"
import {
  Circle, Cookie, Bell, Video, Flame, AlertTriangle, FileText, Download,
  BookmarkCheck, AlertCircle, CheckCheck, Zap,
} from "lucide-react"
import { settingsApi, notificationsApi } from "@/lib/api"
import { cn, parseUTC } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import {
  Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription,
} from "@/components/ui/sheet"

const NOTIF_TYPES = [
  { key: "all", label: "全部", icon: Bell },
  { key: "recommendation", label: "推荐", icon: Zap },
  { key: "new_video", label: "新作品", icon: Video },
  { key: "viral_promotion", label: "爆款", icon: Flame },
  { key: "anomaly_alert", label: "异常", icon: AlertTriangle },
  { key: "transcript_done", label: "文案", icon: FileText },
  { key: "topic_update", label: "选题", icon: BookmarkCheck },
  { key: "system_error", label: "系统", icon: AlertCircle },
]

const LEVEL_COLORS: Record<string, string> = {
  info: "text-blue-400",
  success: "text-green-400",
  warning: "text-orange-400",
  error: "text-red-400",
}

const TYPE_ICONS: Record<string, any> = {
  recommendation: Zap,
  new_video: Video,
  viral_promotion: Flame,
  anomaly_alert: AlertTriangle,
  transcript_done: FileText,
  download_done: Download,
  topic_update: BookmarkCheck,
  system_error: AlertCircle,
  author_refresh: Circle,
}

/** Map notification type to a sensible navigation route. */
function resolveNotifRoute(n: any): string {
  // If backend already provides a specific link_url, use it
  if (n.link_url && n.link_url !== "/") return n.link_url

  switch (n.type) {
    case "recommendation":
      return "/?tab=recommend"
    case "new_video":
    case "viral_promotion":
    case "anomaly_alert":
    case "transcript_done":
      return n.video_id ? `/videos/${n.video_id}` : "/"
    case "topic_update":
      return n.video_id ? `/videos/${n.video_id}` : "/"
    case "system_error":
      return "/settings"
    default:
      return "/"
  }
}

/** Queries to invalidate when navigating from a notification click. */
function getInvalidationKeys(type: string): string[][] {
  switch (type) {
    case "recommendation":
      return [["recommendations-pending"], ["recommendation-stats"]]
    case "new_video":
    case "viral_promotion":
    case "anomaly_alert":
      return [["overview"]]
    default:
      return []
  }
}

function timeAgo(dateStr: string): string {
  const now = Date.now()
  const date = parseUTC(dateStr).getTime()
  const diff = (now - date) / 1000
  if (diff < 60) return "刚刚"
  if (diff < 3600) return `${Math.floor(diff / 60)}分钟前`
  if (diff < 86400) return `${Math.floor(diff / 3600)}小时前`
  return `${Math.floor(diff / 86400)}天前`
}

export function Header() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [panelOpen, setPanelOpen] = useState(false)
  const [activeTab, setActiveTab] = useState("all")

  const { data: autoPipelineData } = useQuery({
    queryKey: ["auto-pipeline"],
    queryFn: settingsApi.getAutoPipeline,
    refetchInterval: 10000,
  })

  const { data: cookieStatus } = useQuery({
    queryKey: ["cookie-status"],
    queryFn: settingsApi.cookieStatus,
    refetchInterval: 30000,
  })

  const { data: unreadData } = useQuery({
    queryKey: ["notifications-unread"],
    queryFn: notificationsApi.unreadCount,
    refetchInterval: 15000,
  })

  const { data: notifData } = useQuery({
    queryKey: ["notifications-list", activeTab],
    queryFn: () => notificationsApi.list({
      page_size: 30,
      ...(activeTab !== "all" ? { type: activeTab } : {}),
    }),
    enabled: panelOpen,
    refetchInterval: panelOpen ? 15000 : false,
  })

  const markRead = useMutation({
    mutationFn: (id: number) => notificationsApi.markRead(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications-unread"] })
      queryClient.invalidateQueries({ queryKey: ["notifications-list"] })
    },
  })

  const markAllRead = useMutation({
    mutationFn: () => notificationsApi.markAllRead(activeTab !== "all" ? activeTab : undefined),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications-unread"] })
      queryClient.invalidateQueries({ queryKey: ["notifications-list"] })
    },
  })

  const isAutoEnabled = autoPipelineData?.auto_enabled
  const hasCookie = cookieStatus?.has_cookie
  const unreadTotal = unreadData?.total || 0
  const notifications = notifData?.items || []

  /** Handle notification item click: mark read, navigate, invalidate stale data. */
  const handleNotifClick = (n: any) => {
    if (!n.is_read) markRead.mutate(n.id)

    const route = resolveNotifRoute(n)
    // Invalidate related queries so destination page shows fresh data
    for (const key of getInvalidationKeys(n.type)) {
      queryClient.invalidateQueries({ queryKey: key })
    }

    navigate(route)
    setPanelOpen(false)
  }

  return (
    <header className="sticky top-0 z-30 h-14 border-b bg-card/80 backdrop-blur-sm flex items-center justify-between px-6">
      <div />
      <div className="flex items-center gap-4">
        {/* Cookie Status */}
        <div className={cn("flex items-center gap-1.5 text-xs", hasCookie ? "text-green-400" : "text-yellow-400")}>
          <Cookie className="h-3.5 w-3.5" />
          {hasCookie ? "Cookie 已配置" : "未配置 Cookie"}
        </div>

        {/* Auto Pipeline Status */}
        <div className={cn("flex items-center gap-1.5 text-xs", isAutoEnabled ? "text-green-400" : "text-zinc-500")}>
          <Circle className={cn("h-2 w-2 fill-current", isAutoEnabled && "animate-pulse")} />
          {isAutoEnabled ? "自动更新中" : "自动更新关闭"}
        </div>

        {/* Notification Bell */}
        <button
          className="relative p-1.5 rounded-md hover:bg-muted transition-colors"
          onClick={() => setPanelOpen(true)}
        >
          <Bell className="h-4.5 w-4.5 text-muted-foreground" />
          {unreadTotal > 0 && (
            <span className="absolute -top-0.5 -right-0.5 h-4 min-w-4 px-1 flex items-center justify-center text-[10px] font-bold text-white bg-red-500 rounded-full">
              {unreadTotal > 99 ? "99+" : unreadTotal}
            </span>
          )}
        </button>

        {/* Notification Sheet (right-side drawer) */}
        <Sheet open={panelOpen} onOpenChange={setPanelOpen}>
          <SheetContent side="right" className="w-[420px] sm:max-w-[420px] p-0 flex flex-col">
            {/* Sheet Header */}
            <SheetHeader className="px-4 pt-4 pb-3 border-b space-y-0">
              <div className="flex items-center justify-between pr-6">
                <SheetTitle className="text-sm font-semibold">通知中心</SheetTitle>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-6 text-[10px] px-2"
                  onClick={() => markAllRead.mutate()}
                  disabled={markAllRead.isPending}
                >
                  <CheckCheck className="h-3 w-3 mr-1" />
                  全部已读
                </Button>
              </div>
              <SheetDescription className="sr-only">系统通知列表</SheetDescription>
            </SheetHeader>

            {/* Type Tabs — sticky below header */}
            <div className="flex gap-1 px-3 py-2 overflow-x-auto scrollbar-hide border-b bg-card shrink-0">
              {NOTIF_TYPES.map((t) => {
                const typeCount = t.key === "all" ? unreadTotal : (unreadData?.by_type?.[t.key] || 0)
                return (
                  <button
                    key={t.key}
                    className={cn(
                      "flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] whitespace-nowrap transition-colors",
                      activeTab === t.key
                        ? "bg-primary text-primary-foreground"
                        : "text-muted-foreground hover:bg-muted"
                    )}
                    onClick={() => setActiveTab(t.key)}
                  >
                    <t.icon className="h-3 w-3" />
                    {t.label}
                    {typeCount > 0 && (
                      <span className={cn(
                        "ml-0.5 text-[9px] font-bold",
                        activeTab === t.key ? "text-primary-foreground" : "text-red-400"
                      )}>
                        {typeCount}
                      </span>
                    )}
                  </button>
                )
              })}
            </div>

            {/* Notification List — scrollable */}
            <div className="flex-1 overflow-y-auto">
              {notifications.length === 0 ? (
                <div className="flex flex-col items-center justify-center py-16 text-muted-foreground">
                  <Bell className="h-8 w-8 mb-2 opacity-30" />
                  <p className="text-sm">暂无通知</p>
                </div>
              ) : (
                notifications.map((n: any) => {
                  const TypeIcon = TYPE_ICONS[n.type] || Bell
                  const levelColor = LEVEL_COLORS[n.level] || "text-muted-foreground"
                  return (
                    <div
                      key={n.id}
                      className={cn(
                        "flex gap-3 px-4 py-3 border-b last:border-b-0 hover:bg-muted/50 transition-colors cursor-pointer",
                        !n.is_read && "bg-primary/5"
                      )}
                      onClick={() => handleNotifClick(n)}
                    >
                      {/* Icon */}
                      <div className={cn("mt-0.5 flex-shrink-0", levelColor)}>
                        <TypeIcon className="h-4 w-4" />
                      </div>

                      {/* Content */}
                      <div className="flex-1 min-w-0">
                        <div className="flex items-start justify-between gap-2">
                          <p className={cn("text-sm font-medium truncate", !n.is_read && "text-foreground", n.is_read && "text-muted-foreground")}>
                            {n.title}
                          </p>
                          {!n.is_read && (
                            <span className="flex-shrink-0 h-2 w-2 rounded-full bg-primary mt-1.5" />
                          )}
                        </div>
                        <p className="text-xs text-muted-foreground mt-0.5 line-clamp-2">{n.message}</p>
                        <p className="text-[10px] text-muted-foreground/60 mt-1">{timeAgo(n.created_at)}</p>
                      </div>

                      {/* Cover thumbnail */}
                      {n.cover_url && (
                        <div className="w-10 h-10 rounded overflow-hidden flex-shrink-0 bg-muted">
                          <img src={n.cover_url} alt="" className="w-full h-full object-cover" />
                        </div>
                      )}
                    </div>
                  )
                })
              )}
            </div>
          </SheetContent>
        </Sheet>
      </div>
    </header>
  )
}
