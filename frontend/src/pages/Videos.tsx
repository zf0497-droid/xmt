import { useState, useCallback } from "react"
import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { useSearchParams } from "react-router-dom"
import { Search, Download, Bookmark, Grid3X3, List, Radio, Calendar, Loader2, Tag, Zap } from "lucide-react"
import { Input } from "@/components/ui/input"
import { Button } from "@/components/ui/button"
import { VideoCard } from "@/components/videos/VideoCard"
import { FilterBar, type FilterBarState, type FilterBarConfig } from "@/components/shared/FilterBar"
import { videosApi, authorsApi, topicsApi, analysisApi } from "@/lib/api"
import { formatCount, viralLevelLabel, formatDate } from "@/lib/utils"
import { useInfiniteScroll } from "@/hooks/useInfiniteScroll"
import { useQuery } from "@tanstack/react-query"
import { toast } from "sonner"
import { VideoFilterBar } from "@/components/video/VideoFilterBar"
import type { SortField, SortOrder, VideoFilters } from "@/components/video/VideoFilterBar"

// ── Filter Config aligned with DemandProfile ──

const VIDEO_SORT_OPTIONS = [
  { value: "content_score", label: "内容评分" },
  { value: "publish_time", label: "发布时间" },
  { value: "digg_count", label: "点赞数" },
  { value: "comment_count", label: "评论数" },
  { value: "share_count", label: "分享数" },
  { value: "collect_count", label: "收藏量" },
]

const VIDEO_QUICK_TAGS = [
  { value: "monitor", label: "独立监控", color: "text-blue-400 border-blue-500/30" },
  { value: "rising+", label: "上升及以上" },
  { value: "hot+", label: "热门及以上" },
  { value: "viral+", label: "爆款及以上" },
  { value: "super_viral", label: "超级爆款", color: "text-rose-400 border-rose-500/30" },
  { value: "today", label: "今天" },
  { value: "3d", label: "3天内" },
  { value: "7d", label: "7天内" },
  { value: "30d", label: "30天内" },
]

const CONTENT_TYPE_TAGS = [
  { value: "cat:seed", label: "种草" },
  { value: "cat:review", label: "测评" },
  { value: "cat:tutorial", label: "教程" },
  { value: "cat:ad", label: "投流" },
  { value: "cat:story", label: "剧情" },
  { value: "cat:knowledge", label: "科普" },
  { value: "cat:opinion", label: "观点" },
  { value: "cat:entertainment", label: "娱乐" },
]

const VIDEO_FILTER_CONFIG: FilterBarConfig = {
  searchPlaceholder: "搜索视频标题、博主...",
  sortOptions: VIDEO_SORT_OPTIONS,
  scoreRanges: [
    { label: "全部", min: 0, max: 100 },
    { label: "90+ 精选", min: 90, max: 100 },
    { label: "70-90 优质", min: 70, max: 89 },
    { label: "50-70 潜力", min: 50, max: 69 },
  ],
  quickTags: [...VIDEO_QUICK_TAGS, ...CONTENT_TYPE_TAGS],
  showScoreRange: true,
  scoreDimensionLabel: "爆款分",
}

// ── Helpers ──

function extractViralLevel(tags: string[]): string {
  if (tags.includes("super_viral")) return "super_viral"
  if (tags.includes("viral+")) return "viral"
  if (tags.includes("hot+")) return "hot"
  if (tags.includes("rising+")) return "rising"
  return "all"
}

function extractTimeFilter(tags: string[]): string {
  for (const t of tags) {
    if (["today", "3d", "7d", "30d"].includes(t)) return t
  }
  return ""
}

function extractContentCategory(tags: string[]): string {
  for (const t of tags) {
    if (t.startsWith("cat:")) return t.slice(4)
  }
  return "all"
}

export default function Videos() {
  const [searchParams] = useSearchParams()
  const queryClient = useQueryClient()
  const [viewMode, setViewMode] = useState<"grid" | "list">("grid")
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set())

  // Unified filter state
  const [filterState, setFilterState] = useState<FilterBarState>({
    search: "",
    sortBy: "publish_time",
    scoreMin: 0,
    scoreMax: 100,
    activeTags: searchParams.get("monitor") === "1" ? ["monitor"] : [],
  })

  // Client-side video filter state
  const [sortField, setSortField] = useState<SortField>("intent_count")
  const [sortOrder, setSortOrder] = useState<SortOrder>("desc")
  const [filters, setFilters] = useState<VideoFilters>({})

  const updateFilter = (partial: Partial<FilterBarState>) => {
    setFilterState((prev) => ({ ...prev, ...partial }))
  }

  // Derived filter values from unified state
  const viralLevel = extractViralLevel(filterState.activeTags)
  const timeFilter = extractTimeFilter(filterState.activeTags)
  const contentCategory = extractContentCategory(filterState.activeTags)
  const monitorFilter = filterState.activeTags.includes("monitor")

  const {
    data,
    isLoading,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: ["videos", filterState.search, viralLevel, sortField, sortOrder, monitorFilter, timeFilter, contentCategory, filterState.scoreMin],
    queryFn: ({ pageParam = 1 }) => videosApi.list({
      page: pageParam,
      page_size: 20,
      sort_by: sortField,
      sort_order: sortOrder,
      ...(filterState.search ? { search: filterState.search } : {}),
      ...(viralLevel !== "all" ? { viral_level: viralLevel } : {}),
      ...(monitorFilter ? { independent_monitor: true } : {}),
      ...(timeFilter ? { time_filter: timeFilter } : {}),
      ...(contentCategory !== "all" ? { content_category: contentCategory } : {}),
    }),
    getNextPageParam: (lastPage: any) =>
      lastPage.page < lastPage.total_pages ? lastPage.page + 1 : undefined,
    initialPageParam: 1,
  })

  const videos = data?.pages.flatMap((p: any) => p.items) || []
  const total = data?.pages[0]?.total || 0

  const loadMore = useCallback(() => {
    if (hasNextPage && !isFetchingNextPage) fetchNextPage()
  }, [hasNextPage, isFetchingNextPage, fetchNextPage])

  const sentinelRef = useInfiniteScroll(loadMore, hasNextPage === true && !isFetchingNextPage)

  const toggleSelect = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const batchBookmark = useMutation({
    mutationFn: async () => {
      const ids = Array.from(selectedIds)
      for (const id of ids) {
        await topicsApi.quick(id, { status: "saved" })
      }
    },
    onSuccess: () => {
      toast.success(`已批量收藏 ${selectedIds.size} 个视频`)
      queryClient.invalidateQueries({ queryKey: ["videos"] })
      queryClient.invalidateQueries({ queryKey: ["topics"] })
      setSelectedIds(new Set())
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const batchDownload = useMutation({
    mutationFn: () => videosApi.batchDownload(Array.from(selectedIds)),
    onSuccess: () => {
      toast.success("批量下载已启动")
      setSelectedIds(new Set())
    },
  })

  const batchClassify = useMutation({
    mutationFn: () => analysisApi.batchClassify(Array.from(selectedIds)),
    onSuccess: (data: any) => {
      const successCount = data?.data?.filter((r: any) => !r.error)?.length || 0
      toast.success(`已完成 ${successCount} 个视频的智能分类`)
      queryClient.invalidateQueries({ queryKey: ["videos"] })
      setSelectedIds(new Set())
    },
    onError: (err: Error) => toast.error(err.message),
  })

  return (
    <div className="space-y-6">
      {/* Video Filter Bar */}
      {videos.length > 0 && (
        <VideoFilterBar
          sortField={sortField}
          sortOrder={sortOrder}
          filters={filters}
          onSortChange={(field, order) => {
            setSortField(field)
            setSortOrder(order)
          }}
          onFiltersChange={setFilters}
          totalCount={total}
        />
      )}

      {/* Batch Actions */}
      {selectedIds.size > 0 && (
        <div className="flex items-center gap-3 px-4 py-2.5 bg-primary/5 border border-primary/20 rounded-lg">
          <span className="text-sm text-muted-foreground">已选 <span className="text-foreground font-medium">{selectedIds.size}</span> 个</span>
          <div className="flex items-center gap-2 ml-auto">
            <Button
              size="sm"
              variant="outline"
              className="h-8 text-sm"
              onClick={() => batchBookmark.mutate()}
              disabled={batchBookmark.isPending}
            >
              <Bookmark className="h-3.5 w-3.5 mr-1.5" />
              {batchBookmark.isPending ? "收藏中..." : "批量收藏"}
            </Button>
            <Button size="sm" variant="outline" className="h-8 text-sm" onClick={() => batchDownload.mutate()}>
              <Download className="h-3.5 w-3.5 mr-1.5" />批量下载
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="h-8 text-sm"
              onClick={() => batchClassify.mutate()}
              disabled={batchClassify.isPending}
            >
              <Zap className="h-3.5 w-3.5 mr-1.5" />
              {batchClassify.isPending ? "分类中..." : "智能分类"}
            </Button>
            <Button size="sm" variant="ghost" className="h-8 text-sm" onClick={() => setSelectedIds(new Set())}>
              取消选择
            </Button>
          </div>
        </div>
      )}

      {/* Content */}
      {isLoading ? (
        <div className="grid grid-cols-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-5">
          {[1, 2, 3, 4, 5, 6, 7, 8].map((i) => (
            <div key={i} className="aspect-[3/5] bg-card animate-pulse rounded-xl border" />
          ))}
        </div>
      ) : videos.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-24 text-muted-foreground">
          <p className="text-lg mb-2">暂无视频</p>
          <p className="text-sm">添加博主后，系统会自动抓取视频</p>
        </div>
      ) : viewMode === "grid" ? (
        <div className="grid grid-cols-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-5">
          {videos.map((video: any) => (
            <VideoCard
              key={video.id}
              video={video}
              selected={selectedIds.has(video.id)}
              onSelect={toggleSelect}
            />
          ))}
        </div>
      ) : (
        /* List View */
        <div className="space-y-2">
          {videos.map((video: any) => (
            <div key={video.id} className="flex items-center gap-4 p-4 rounded-lg border hover:border-primary/30 transition-colors">
              <div className="w-20 h-24 rounded-lg bg-muted overflow-hidden flex-shrink-0">
                {video.cover_url && <img src={video.cover_url} alt="" className="w-full h-full object-cover" />}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium truncate">{video.desc || "无标题"}</p>
                <p className="text-sm text-muted-foreground mt-1">@{video.author_nickname} · {formatDate(video.publish_time)}</p>
              </div>
              <div className="flex items-center gap-5 text-sm text-muted-foreground">
                <span>{formatCount(video.digg_count)} 赞</span>
                <span>{formatCount(video.comment_count)} 评论</span>
              </div>
              <div className="flex items-center gap-2">
                {(video.content_score || 0) > 0 && (
                  <span className={`text-sm font-bold ${(video.content_score || 0) >= 7 ? "text-green-400" : (video.content_score || 0) >= 5 ? "text-blue-400" : "text-muted-foreground"}`}>
                    {(video.content_score || 0).toFixed(1)}分
                  </span>
                )}
                {video.is_quality_work && (
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400">优质</span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Infinite scroll sentinel */}
      {videos.length > 0 && (
        <div ref={sentinelRef} className="flex items-center justify-center py-6">
          {isFetchingNextPage && (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              加载中...
            </div>
          )}
          {!hasNextPage && (
            <span className="text-sm text-muted-foreground/60">- 已加载全部 {total} 条 -</span>
          )}
        </div>
      )}
    </div>
  )
}
