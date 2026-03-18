import { useState, lazy, Suspense } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Users, Music, Video, Search, Trash2, Loader2, AlertTriangle, Plus,
} from "lucide-react"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { discoveryApi, videosApi, bgmApi, seoLibraryApi } from "@/lib/api"
import { toast } from "sonner"
import { AddAuthorDialog } from "@/components/authors/AddAuthorDialog"

// Lazy-load tab content components
const AuthorLibraryTab = lazy(() => import("@/components/resources/AuthorLibraryTab"))
const AudioLibraryTab = lazy(() => import("@/components/resources/AudioLibraryTab"))
const VideoLibraryTab = lazy(() => import("@/components/resources/VideoLibraryTab"))
const SeoLibraryTab = lazy(() => import("@/components/resources/SeoLibraryTab"))

const MAIN_TABS = [
  { id: "authors", icon: Users, label: "博主库" },
  { id: "audio", icon: Music, label: "音频库" },
  { id: "video", icon: Video, label: "视频库" },
  { id: "seo", icon: Search, label: "SEO库" },
] as const

type MainTab = (typeof MAIN_TABS)[number]["id"]

const TAB_LABELS: Record<MainTab, string> = {
  authors: "博主库",
  audio: "音频库",
  video: "视频库",
  seo: "SEO库",
}

function TabLoading() {
  return (
    <div className="flex items-center justify-center h-64">
      <div className="text-sm text-muted-foreground">加载中...</div>
    </div>
  )
}

export default function ResourceHub() {
  const queryClient = useQueryClient()
  const [activeTab, setActiveTab] = useState<MainTab>("authors")
  const [clearConfirm, setClearConfirm] = useState(false)

  const clearMutation = useMutation({
    mutationFn: async () => {
      switch (activeTab) {
        case "authors":
          return discoveryApi.clearAllAuthors()
        case "audio":
          return bgmApi.clearAll()
        case "video":
          return videosApi.clearAll()
        case "seo":
          return seoLibraryApi.clearAll()  // 修复：使用seoLibraryApi.clearAll()
      }
    },
    onSuccess: (data) => {
      // Check if the response indicates success
      if (data?.success === false || data?.ok === false) {
        toast.error(`清除失败: ${data?.message || '未知错误'}`)
        setClearConfirm(false)
        return
      }

      toast.success(data?.message || `${TAB_LABELS[activeTab]} 数据已全部清除`)
      setClearConfirm(false)

      // Invalidate specific queries based on active tab
      switch (activeTab) {
        case "authors":
          queryClient.invalidateQueries({ queryKey: ["discovered-authors"] })
          queryClient.invalidateQueries({ queryKey: ["discovery"] })
          break
        case "audio":
          queryClient.invalidateQueries({ queryKey: ["bgm"] })
          break
        case "video":
          queryClient.invalidateQueries({ queryKey: ["library"] })
          break
        case "seo":
          queryClient.invalidateQueries({ queryKey: ["seo-library"] })
          break
      }

      // Force refetch all queries to ensure UI updates
      queryClient.refetchQueries()
    },
    onError: (err: Error) => {
      toast.error(`清除失败: ${err.message}`)
      setClearConfirm(false)
    },
  })

  return (
    <div className="space-y-0 -mt-4 -mx-6">
      {/* ── Top Tab Bar ── */}
      <div className="sticky top-14 z-20 bg-card/90 backdrop-blur-sm border-b px-6">
        <div className="flex items-center gap-1 h-11">
          {MAIN_TABS.map((tab) => (
            <button
              key={tab.id}
              onClick={() => { setActiveTab(tab.id); setClearConfirm(false) }}
              className={cn(
                "flex items-center gap-1.5 px-4 py-2 rounded-md text-sm font-medium transition-all",
                activeTab === tab.id
                  ? "bg-primary/10 text-primary"
                  : "text-muted-foreground hover:text-foreground hover:bg-accent"
              )}
            >
              <tab.icon className="h-4 w-4" />
              {tab.label}
            </button>
          ))}

          {/* Action Buttons */}
          <div className="ml-auto flex items-center gap-2">
            {activeTab === "authors" && <AddAuthorDialog />}
            <Button
              variant="ghost"
              size="sm"
              className="h-8 text-xs text-muted-foreground hover:text-red-400"
              onClick={() => setClearConfirm(true)}
              disabled={clearMutation.isPending}
            >
              {clearMutation.isPending
                ? <Loader2 className="h-3.5 w-3.5 mr-1.5 animate-spin" />
                : <Trash2 className="h-3.5 w-3.5 mr-1.5" />}
              清空{TAB_LABELS[activeTab]}
            </Button>
          </div>
        </div>
      </div>

      {/* ── Clear Confirmation ── */}
      {clearConfirm && (
        <div className="px-6 pt-3">
          <div className="rounded-lg border border-red-500/30 bg-red-500/5 p-3 flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-red-400 shrink-0 mt-0.5" />
            <div className="flex-1 space-y-2">
              <p className="text-sm font-medium text-red-400">确认清空 {TAB_LABELS[activeTab]}?</p>
              <p className="text-xs text-muted-foreground">
                此操作将<span className="text-red-400 font-semibold">永久删除</span>该模块下的所有数据，不可恢复。请确认是否继续。
              </p>
              <div className="flex gap-2 pt-1">
                <Button
                  size="sm"
                  variant="destructive"
                  className="h-7 text-xs"
                  onClick={() => clearMutation.mutate()}
                  disabled={clearMutation.isPending}
                >
                  {clearMutation.isPending ? <Loader2 className="h-3 w-3 mr-1 animate-spin" /> : null}
                  确认清空
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  className="h-7 text-xs"
                  onClick={() => setClearConfirm(false)}
                >
                  取消
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ── Tab Content ── */}
      <div className="px-6 py-4">
        <Suspense fallback={<TabLoading />}>
          {activeTab === "authors" && <AuthorLibraryTab />}
          {activeTab === "audio" && <AudioLibraryTab />}
          {activeTab === "video" && <VideoLibraryTab />}
          {activeTab === "seo" && <SeoLibraryTab />}
        </Suspense>
      </div>
    </div>
  )
}
