import { useState, useCallback, useMemo, useRef, useEffect, useSyncExternalStore } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import {
  Search, Users, Video, UserPlus, Loader2, ExternalLink,
  Heart, MessageCircle, Share2, Bookmark, ArrowUpDown,
  CalendarDays, CheckCircle2, Play, Filter,
  RefreshCw, AlertTriangle, X, Eye, Copy, Check, UserMinus,
  Tag, Plus, Trash2, Clock, Sparkles, Zap, ChevronDown, Bot, TrendingUp, Timer,
} from "lucide-react"
import { discoveryApi, libraryApi } from "@/lib/api"
import VideoDetailSheet from "@/components/videos/VideoDetailSheet"
import { VideoCard } from "@/components/videos/VideoCard"
import { formatCount } from "@/lib/utils"
import { toast } from "sonner"
import { cn } from "@/lib/utils"
import {
  subscribe as smSubscribe,
  getSnapshot as smGetSnapshot,
  startSearch,
  cancelSearch,
  retrySearch,
  setKeyword as smSetKeyword,
  setSearchType as smSetSearchType,
  setSortBy as smSetSortBy,
  setTimeFilter as smSetTimeFilter,
  clearError as smClearError,
  clearFilters as smClearFilters,
  updateLocalMonitored,
  updateItemMonitorState,
  setCaptchaCallback,
  setCookieExpiredCallback,
} from "@/lib/searchManager"
import { VideoFilterBar } from "@/components/video/VideoFilterBar"
import type { SortField, SortOrder, VideoFilters } from "@/components/video/VideoFilterBar"
import { applyVideoFilters, sortVideos } from "@/lib/videoFilters"

// ── Constants ──
const SEARCH_TABS = [
  { key: "video", label: "视频" },
]

// ── Local Sort Options (applied on client-side data) ──
const SORT_OPTIONS = [
  { value: "default", label: "综合排序" },
  { value: "digg_count", label: "点赞数" },
  { value: "comment_count", label: "评论数" },
  { value: "share_count", label: "分享数" },
  { value: "collect_count", label: "收藏量" },
  { value: "publish_time", label: "发布时间" },
]

// ── Local Time Filter (applied on client-side data) ──
const TIME_OPTIONS = [
  { value: "", label: "全部时间" },
  { value: "1d", label: "一天内" },
  { value: "3d", label: "3天内" },
  { value: "7d", label: "一周内" },
  { value: "30d", label: "一个月内" },
  { value: "180d", label: "半年内" },
]

// ── Local Duration Filter ──
// Duration filter removed per UX simplification

// ── Empty search diagnostic component ──

function InitialLoadingIndicator({ onCancel }: { onCancel: () => void }) {
  const [elapsed, setElapsed] = useState(0)

  useEffect(() => {
    const t = setInterval(() => setElapsed((e) => e + 1), 1000)
    return () => clearInterval(t)
  }, [])

  return (
    <div className="flex items-center justify-center py-16">
      <div className="text-center space-y-3">
        <Loader2 className="h-8 w-8 animate-spin text-primary mx-auto" />
        <p className="text-sm text-muted-foreground">
          正在连接抖音搜索...
          {elapsed >= 5 && (
            <span className="text-muted-foreground/60 ml-1">（{elapsed}s）</span>
          )}
        </p>
        {elapsed >= 15 && elapsed < 30 && (
          <p className="text-xs text-amber-400/70">浏览器正在加载页面，请耐心等待...</p>
        )}
        {elapsed >= 30 && (
          <div className="space-y-2">
            <p className="text-xs text-amber-400">
              <AlertTriangle className="h-3 w-3 inline mr-1" />
              等待时间较长，可能遇到网络问题或抖音限流
            </p>
            <Button variant="outline" size="sm" className="gap-1.5" onClick={onCancel}>
              <X className="h-3.5 w-3.5" />
              停止并重试
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}


function EmptySearchDiagnostic({ onRetry }: { onRetry: () => void }) {
  // Shows guidance when search returns 0 results (anti-bot or captcha)
  return (
    <div className="text-center py-16 text-muted-foreground">
      <Search className="h-10 w-10 mx-auto mb-3 opacity-30" />
      <p className="font-medium">未获取到搜索结果</p>
      <div className="mt-3 space-y-2 max-w-md mx-auto">
        <p className="text-sm text-amber-400 flex items-center justify-center gap-1.5">
          <AlertTriangle className="h-3.5 w-3.5" />
          抖音搜索返回空结果，可能是触发了反爬验证
        </p>
        <div className="text-xs space-y-1 text-left bg-muted/30 rounded-lg p-3">
          <p className="font-medium text-foreground/70 mb-1.5">排查步骤：</p>
          <p>1. 在真实浏览器中打开 <a href="https://www.douyin.com/search" target="_blank" rel="noopener" className="text-blue-400 underline">douyin.com/search</a> 进行一次搜索</p>
          <p>2. 如果出现滑动验证码，手动完成验证</p>
          <p>3. 验证通过后重新导出 Cookie 并在设置页更新</p>
          <p>4. 回到此页面重新搜索</p>
        </div>
        <p className="text-xs opacity-60">提示：频繁搜索会触发抖音限流，建议每次搜索间隔 1-2 分钟</p>
      </div>
      <Button variant="outline" size="sm" className="mt-4 gap-1.5" onClick={onRetry}>
        <RefreshCw className="h-3.5 w-3.5" />
        重新搜索
      </Button>
    </div>
  )
}


export default function Discovery() {
  const queryClient = useQueryClient()

  // ── Global search state from searchManager ──
  const ss = useSyncExternalStore(smSubscribe, smGetSnapshot)
  const keyword = ss.keyword
  const searchType = ss.searchType
  const isStreaming = ss.isStreaming
  const streamItems = ss.items
  const streamPage = ss.page
  const streamTotal = ss.total
  const streamDone = ss.done
  const streamError = ss.error
  const searchTriggered = ss.searchTriggered
  const relatedKeywords = ss.relatedKeywords
  const cooldownRemaining = ss.cooldownRemaining
  const sortBy = ss.sortBy
  const timeFilter = ss.timeFilter
  const localMonitored = ss.localMonitored

  // Captcha verification state
  const [showCaptchaDialog, setShowCaptchaDialog] = useState(false)
  const [captchaStatus, setCaptchaStatus] = useState<string>("idle") // idle | browser_opening | waiting_user | waiting_user_login | solved | timeout | error
  const [captchaMessage, setCaptchaMessage] = useState("")
  const [captchaCookieId, setCaptchaCookieId] = useState(0)
  const [captchaPhone, setCaptchaPhone] = useState("")
  const captchaAbortRef = useRef<AbortController | null>(null)

  // Video detail sheet state
  const [selectedVideo, setSelectedVideo] = useState<any>(null)

  // Video filter and sort state
  const [sortField, setSortField] = useState<SortField>("engagement")
  const [sortOrder, setSortOrder] = useState<SortOrder>("desc")
  const [filters, setFilters] = useState<VideoFilters>({})

  // Collect to viral library state tracking (aweme_id → status)
  const [collectingIds, setCollectingIds] = useState<Set<string>>(new Set())
  const [collectedIds, setCollectedIds] = useState<Set<string>>(new Set())

  const handleCollectItem = useCallback(async (video: any) => {
    const awemeId = video.aweme_id
    if (!awemeId || collectingIds.has(awemeId) || collectedIds.has(awemeId)) return
    setCollectingIds((prev) => new Set(prev).add(awemeId))
    try {
      const author = video.author || {}
      await libraryApi.collectSearchItem({
        aweme_id: awemeId,
        desc: video.desc || "",
        cover_url: video.cover_url || "",
        duration: video.duration || 0,
        author_nickname: author.nickname || "",
        author_sec_uid: author.sec_uid || "",
        author_avatar_url: author.avatar_url || "",
        author_follower_count: author.follower_count || 0,
        digg_count: video.digg_count || 0,
        comment_count: video.comment_count || 0,
        share_count: video.share_count || 0,
        collect_count: video.collect_count || 0,
        play_count: video.play_count || 0,
      })
      setCollectedIds((prev) => new Set(prev).add(awemeId))
      toast.success("已加入爆款素材库")
      queryClient.invalidateQueries({ queryKey: ["library"] })
    } catch (e: any) {
      toast.error(e?.message || "加入素材库失败")
    } finally {
      setCollectingIds((prev) => {
        const next = new Set(prev)
        next.delete(awemeId)
        return next
      })
    }
  }, [collectingIds, collectedIds, queryClient])

  // Keyword management state
  const [showKeywordPanel, setShowKeywordPanel] = useState(false)
  const [newKeyword, setNewKeyword] = useState("")
  const [newScheduleMinutes, setNewScheduleMinutes] = useState(720)
  const [newPublishDays, setNewPublishDays] = useState(0)

  // Debounced keyword for suggestions (200ms for fast autocomplete)
  const [debouncedKw, setDebouncedKw] = useState("")
  useEffect(() => {
    const t = setTimeout(() => setDebouncedKw(keyword.trim()), 200)
    return () => clearTimeout(t)
  }, [keyword])
  const [showSugDropdown, setShowSugDropdown] = useState(false)
  const searchInputRef = useRef<HTMLInputElement>(null)
  const sugDropdownRef = useRef<HTMLDivElement>(null)

  // Douyin search suggestions (autocomplete)
  const { data: suggestionsData } = useQuery({
    queryKey: ["search-suggestions", debouncedKw],
    queryFn: () => discoveryApi.searchSuggestions(debouncedKw),
    enabled: debouncedKw.length >= 2 && !isStreaming,
    staleTime: 120000,
  })

  // Close dropdown on outside click
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (
        sugDropdownRef.current && !sugDropdownRef.current.contains(e.target as Node) &&
        searchInputRef.current && !searchInputRef.current.contains(e.target as Node)
      ) {
        setShowSugDropdown(false)
      }
    }
    document.addEventListener("mousedown", handler)
    return () => document.removeEventListener("mousedown", handler)
  }, [])

  // Recommended keywords (fallback when no input)
  const { data: recommendedKw } = useQuery({
    queryKey: ["recommended-keywords"],
    queryFn: discoveryApi.recommendedKeywords,
  })

  // Monitored keywords
  const { data: keywordsData, refetch: refetchKeywords } = useQuery({
    queryKey: ["discovery-keywords"],
    queryFn: discoveryApi.listKeywords,
  })
  const monitoredKeywords = keywordsData?.items || []

  const addKeywordMut = useMutation({
    mutationFn: (data: { keyword: string; schedule_minutes: number; search_publish_days?: number }) =>
      discoveryApi.addKeyword({ keyword: data.keyword, schedule_minutes: data.schedule_minutes, search_publish_days: data.search_publish_days }),
    onSuccess: () => {
      toast.success("关键词已添加到监控")
      setNewKeyword("")
      refetchKeywords()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const deleteKeywordMut = useMutation({
    mutationFn: (id: number) => discoveryApi.deleteKeyword(id),
    onMutate: async (id: number) => {
      await queryClient.cancelQueries({ queryKey: ["discovery-keywords"] })
      const prev = queryClient.getQueryData<any>(["discovery-keywords"])
      queryClient.setQueryData(["discovery-keywords"], (old: any) =>
        old ? { ...old, items: old.items.filter((kw: any) => kw.id !== id) } : old
      )
      return { prev }
    },
    onError: (_e: Error, _id, ctx) => {
      if (ctx?.prev) queryClient.setQueryData(["discovery-keywords"], ctx.prev)
      toast.error("删除失败，系统繁忙请稍后重试")
    },
    onSettled: () => refetchKeywords(),
  })

  const updateKeywordMut = useMutation({
    mutationFn: ({ id, data }: { id: number; data: any }) => discoveryApi.updateKeyword(id, data),
    onMutate: async ({ id, data }) => {
      await queryClient.cancelQueries({ queryKey: ["discovery-keywords"] })
      const prev = queryClient.getQueryData<any>(["discovery-keywords"])
      queryClient.setQueryData(["discovery-keywords"], (old: any) =>
        old ? { ...old, items: old.items.map((kw: any) => kw.id === id ? { ...kw, ...data } : kw) } : old
      )
      return { prev }
    },
    onError: (_e: Error, _vars, ctx) => {
      if (ctx?.prev) queryClient.setQueryData(["discovery-keywords"], ctx.prev)
      toast.error("操作失败，系统繁忙请稍后重试")
    },
    onSettled: () => refetchKeywords(),
  })

  // AI keyword generation
  const [isGeneratingKeywords, setIsGeneratingKeywords] = useState(false)
  const [generatedKeywords, setGeneratedKeywords] = useState<any[]>([])
  const handleGenerateKeywords = useCallback(async (autoAdd: boolean) => {
    setIsGeneratingKeywords(true)
    setGeneratedKeywords([])
    try {
      const result = await discoveryApi.generateKeywords({ auto_add: autoAdd, max_keywords: 20 })
      if (autoAdd && result?.added_ids?.length) {
        toast.success(`AI 已生成并添加 ${result.added_ids.length} 个关键词`)
        refetchKeywords()
      } else if (result?.keywords?.length) {
        setGeneratedKeywords(result.keywords)
        toast.success(`AI 生成了 ${result.keywords.length} 个候选关键词`)
      } else {
        toast.info(result?.message || "AI 未生成新关键词，请先配置需求模板")
      }
    } catch (e: any) {
      toast.error(e?.message || "AI 关键词生成失败")
    } finally {
      setIsGeneratingKeywords(false)
    }
  }, [refetchKeywords])

  // SEO keywords state
  const [showSeoPanel, setShowSeoPanel] = useState(false)
  const [seoExcluded, setSeoExcluded] = useState<Set<string>>(new Set())
  const { data: seoData } = useQuery({
    queryKey: ["seo-keywords", keyword.trim()],
    queryFn: () => discoveryApi.seoKeywords(keyword.trim() || undefined),
    enabled: showSeoPanel || (streamDone && !isStreaming && searchTriggered),
  })

  // ── Dedup + Local Filtering + Sorting ──
  const allRawItems = useMemo(() => {
    const seen = new Set<string>()
    return streamItems.filter((item: any) => {
      const key = item.aweme_id || item.sec_uid
      if (!key || seen.has(key)) return false
      seen.add(key)
      return true
    })
  }, [streamItems])

  // Apply monitored state from local tracking
  const itemsWithMonitorState = useMemo(() => {
    return allRawItems.map((item) => {
      if (item._result_type === "video" && item.author) {
        const secUid = item.author.sec_uid || ""
        if (localMonitored.has(secUid)) {
          return { ...item, author: { ...item.author, is_monitored: true } }
        }
      }
      if (item._result_type === "user") {
        const secUid = item.sec_uid || ""
        if (localMonitored.has(secUid)) {
          return { ...item, is_monitored: true }
        }
      }
      return item
    })
  }, [allRawItems, localMonitored])

  // Separate video/user items
  const allVideoItems = useMemo(() =>
    itemsWithMonitorState.filter((v: any) => v._result_type === "video"), [itemsWithMonitorState])
  const allUserItems = useMemo(() =>
    itemsWithMonitorState.filter((u: any) => u._result_type === "user"), [itemsWithMonitorState])

  // Apply local filters on video items (using new VideoFilterBar)
  const filteredVideoItems = useMemo(() => {
    const filtered = applyVideoFilters(allVideoItems, filters)
    return sortVideos(filtered, sortField, sortOrder)
  }, [allVideoItems, filters, sortField, sortOrder])

  // Compute author frequency analysis (how many videos per author in this search)
  const authorFrequencyMap = useMemo(() => {
    const map = new Map<string, { count: number; nickname: string }>()
    for (const item of allVideoItems) {
      const secUid = item.author?.sec_uid
      if (!secUid) continue
      const existing = map.get(secUid)
      if (existing) {
        existing.count++
      } else {
        map.set(secUid, { count: 1, nickname: item.author?.nickname || "" })
      }
    }
    return map
  }, [allVideoItems])

  // Compute high-freq hashtags and description keywords from live search results
  const liveHashtags = useMemo(() => {
    const counts: Record<string, number> = {}
    for (const item of allVideoItems) {
      const desc: string = item.desc || ""
      const tags = desc.match(/#([^\s#]+)/g)
      if (tags) {
        for (const raw of tags) {
          const tag = raw.slice(1).trim()
          if (tag.length >= 2 && tag.length <= 30) {
            counts[tag] = (counts[tag] || 0) + 1
          }
        }
      }
    }
    return Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 50)
      .map(([tag, count]) => ({ tag, count }))
  }, [allVideoItems])

  const liveDescKeywords = useMemo(() => {
    const counts: Record<string, number> = {}
    const stopWords = new Set([
      "可以", "没有", "就是", "什么", "我们", "他们", "你们", "这个", "那个",
      "一个", "不是", "已经", "但是", "还是", "因为", "所以", "如果", "虽然",
      "非常", "真的", "其实", "应该", "怎么", "为什么", "这样", "那样", "自己",
    ])
    for (const item of allVideoItems) {
      const desc: string = (item.desc || "").replace(/#[^\s#]+/g, "").replace(/@[^\s@]+/g, "")
      const segs = desc.match(/[\u4e00-\u9fff]{2,8}/g)
      if (segs) {
        for (const seg of segs) {
          if (!stopWords.has(seg)) {
            counts[seg] = (counts[seg] || 0) + 1
          }
        }
      }
    }
    return Object.entries(counts)
      .filter(([, c]) => c >= 2)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 30)
      .map(([word, count]) => ({ word, count }))
  }, [allVideoItems])

  // Display items (video-only mode)
  const displayItems = filteredVideoItems

  // Counts
  const totalRaw = allVideoItems.length
  const totalFiltered = displayItems.length
  const hasActiveFilters = Object.keys(filters).some(k => filters[k as keyof VideoFilters])
  const activeFilterCount = Object.keys(filters).filter(k => filters[k as keyof VideoFilters]).length

  // Progress percentage
  const progressPct = isStreaming ? Math.min((streamPage / 15) * 100, 95) : (streamDone ? 100 : 0)

  // ── Mutations ──
  const addAuthorMut = useMutation({
    mutationFn: ({ secUid, hints }: { secUid: string; hints?: { nickname?: string; avatar_url?: string; signature?: string; follower_count?: number } }) =>
      discoveryApi.addAuthor(secUid, undefined, hints),
    onSuccess: (data, vars) => {
      toast.success(data?.data?.nickname ? `已添加 ${data.data.nickname} 到监控列表` : "已添加到监控列表")
      updateLocalMonitored(vars.secUid, true)
      queryClient.invalidateQueries({ queryKey: ["authors"] })
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const addVideoAuthorMut = useMutation({
    mutationFn: ({ secUid, hints }: { secUid: string; hints?: { nickname?: string; avatar_url?: string; follower_count?: number } }) =>
      discoveryApi.addVideoAuthor(secUid, undefined, hints),
    onSuccess: (data, vars) => {
      toast.success(data?.message || "博主已添加，视频将在刷新后入库")
      updateLocalMonitored(vars.secUid, true)
      queryClient.invalidateQueries({ queryKey: ["authors"] })
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const removeAuthorMut = useMutation({
    mutationFn: ({ secUid }: { secUid: string }) => discoveryApi.removeAuthor(secUid),
    onSuccess: (data, vars) => {
      toast.success(data?.message || "已取消监控")
      updateLocalMonitored(vars.secUid, false)
      updateItemMonitorState(vars.secUid, false)
      queryClient.invalidateQueries({ queryKey: ["authors"] })
    },
    onError: (err: Error) => toast.error(err.message),
  })

  // Helper: check if a sec_uid is monitored
  const isMonitored = useCallback((secUid: string) => localMonitored.has(secUid), [localMonitored])
  // ── Cookie expired / captcha bridge ──
  useEffect(() => {
    setCookieExpiredCallback((data) => {
      setShowCaptchaDialog(true)
      setCaptchaStatus("idle")
      setCaptchaCookieId(0)
      setCaptchaPhone("")
      setCaptchaMessage(data.message || "Cookie 已失效，请点击下方按钮获取新 Cookie")
    })
    setCaptchaCallback((data: any) => {
      setShowCaptchaDialog(true)
      setCaptchaStatus("idle")
      setCaptchaCookieId(data?.cookie_id || 0)
      setCaptchaPhone(data?.phone || "")
      const phoneLabel = data?.phone ? ` (${data.phone.slice(0, 3)}****)` : ""
      setCaptchaMessage(`抖音触发了反爬验证${phoneLabel}，需要手动验证后才能搜索`)
    })
    return () => {
      setCookieExpiredCallback(null)
      setCaptchaCallback(null)
    }
  }, [])

  // ── Handlers ──
  const triggerSearch = useCallback((overrides?: Record<string, any>) => {
    startSearch({
      keyword: overrides?.keyword,
      search_type: overrides?.search_type,
    })
  }, [])

  const handleTabChange = (tab: string) => {
    smSetSearchType(tab)
    if (searchTriggered && keyword.trim()) {
      startSearch({ search_type: tab })
    }
  }

  const handleKeywordClick = (kw: string) => {
    smSetKeyword(kw)
    startSearch({ keyword: kw })
  }

  const handleRetry = () => {
    if (!retrySearch()) {
      toast.info("请稍等几秒后重试，避免请求过于频繁")
    }
  }

  const handleCancelStream = () => {
    cancelSearch()
  }

  // ── Captcha verification handler ──
  // Only acquires cookies. After success, user retries search normally (headless XHR).
  const handleStartCaptchaVerify = useCallback(() => {
    setCaptchaStatus("browser_opening")
    setCaptchaMessage("正在打开浏览器窗口...")

    const controller = discoveryApi.captchaVerifyStream(
      keyword || "全屋定制",
      {
        onStatus: (data) => {
          setCaptchaStatus(data.status)
          if (data.message) setCaptchaMessage(data.message)

          if (data.status === "solved" && data.cookies_saved) {
            setCaptchaMessage("验证通过！Cookie 已保存，请关闭弹窗后重新搜索")
            setTimeout(() => {
              setShowCaptchaDialog(false)
              setCaptchaStatus("idle")
              toast.success("Cookie 获取成功！现在可以正常搜索了")
            }, 2000)
          }
        },
        onDone: () => {
          // Stream ended
        },
        onError: (error) => {
          setCaptchaStatus("error")
          setCaptchaMessage(error)
        },
      },
      {
        cookie_id: captchaCookieId || undefined,
        phone: captchaPhone || undefined,
      },
    )
    captchaAbortRef.current = controller
  }, [keyword, captchaCookieId, captchaPhone])

  const handleCloseCaptchaDialog = () => {
    if (captchaAbortRef.current) {
      captchaAbortRef.current.abort()
      captchaAbortRef.current = null
    }
    setShowCaptchaDialog(false)
    setCaptchaStatus("idle")
  }

  const clearFilters = () => {
    smClearFilters()
  }

  const showFilters = true

  return (
    <div className="space-y-5">
      {/* ── Search Bar (doubles as progress bar during streaming) ── */}
      <div className="flex gap-3 items-center">
        <div className="relative flex-1">
          {/* Progress bar fill inside input */}
          {isStreaming && (
            <div
              className="absolute inset-0 rounded-md bg-primary/8 transition-all duration-500 ease-out pointer-events-none z-0"
              style={{ width: `${progressPct}%` }}
            />
          )}
          {isStreaming ? (
            <div className="relative z-10 flex items-center h-10 px-3 gap-2">
              <Loader2 className="h-4 w-4 animate-spin text-primary shrink-0" />
              <span className="text-sm text-muted-foreground truncate">
                搜索中 · 第 {streamPage} 页
                {streamTotal > 0 && (
                  <span className="text-foreground font-medium ml-1">{streamTotal} 条结果</span>
                )}
              </span>
            </div>
          ) : (
            <>
              <Button
                variant="ghost"
                size="sm"
                className="absolute left-2 top-1/2 -translate-y-1/2 h-7 px-2 text-xs z-10 gap-1"
                onClick={() => setShowKeywordPanel(!showKeywordPanel)}
              >
                <Tag className="h-3 w-3" />
                监控
                {monitoredKeywords.length > 0 && (
                  <Badge variant="secondary" className="h-4 px-1 text-[10px] ml-0.5">
                    {monitoredKeywords.length}
                  </Badge>
                )}
              </Button>
              <Search className="absolute left-20 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground z-10" />
              <Input
                ref={searchInputRef}
                className="pl-28 h-10 text-sm"
                placeholder="输入关键词搜索抖音内容..."
                value={keyword}
                onChange={(e) => { smSetKeyword(e.target.value); setShowSugDropdown(true) }}
                onFocus={() => setShowSugDropdown(true)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") { setShowSugDropdown(false); triggerSearch() }
                  if (e.key === "Escape") setShowSugDropdown(false)
                }}
              />
              {/* Autocomplete dropdown */}
              {showSugDropdown && !isStreaming && debouncedKw.length >= 2 && suggestionsData?.sug_list?.length > 0 && (
                <div
                  ref={sugDropdownRef}
                  className="absolute left-0 right-0 top-full mt-1 z-50 bg-background border border-border rounded-lg shadow-xl overflow-hidden"
                >
                  {suggestionsData.sug_list.map((sug: string, i: number) => (
                    <button
                      key={sug}
                      className={cn(
                        "w-full text-left px-3 py-2 text-sm hover:bg-muted/60 transition-colors flex items-center gap-2",
                        i === 0 && "pt-2.5",
                        i === suggestionsData.sug_list.length - 1 && "pb-2.5",
                      )}
                      onMouseDown={(e) => {
                        e.preventDefault()
                        smSetKeyword(sug)
                        setShowSugDropdown(false)
                        triggerSearch({ keyword: sug })
                      }}
                    >
                      <Search className="h-3 w-3 text-muted-foreground/50 shrink-0" />
                      <span dangerouslySetInnerHTML={{
                        __html: sug.replace(
                          new RegExp(`(${debouncedKw.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi'),
                          '<span class="text-primary font-medium">$1</span>'
                        )
                      }} />
                    </button>
                  ))}
                </div>
              )}
            </>
          )}
          {/* Subtle progress track at bottom of input */}
          {isStreaming && (
            <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-muted rounded-b-md overflow-hidden">
              <div
                className="h-full bg-primary transition-all duration-500 ease-out"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          )}
        </div>
        {isStreaming ? (
          <Button variant="outline" className="h-10 px-4" onClick={handleCancelStream}>
            <X className="h-4 w-4 mr-1.5" />
            停止
          </Button>
        ) : (
          <Button className="h-10 px-6" onClick={() => triggerSearch()} disabled={!keyword.trim()}>
            <Search className="h-4 w-4 mr-1.5" />
            搜索
          </Button>
        )}
      </div>

      {/* ── Keyword Management Panel (expanded) ── */}
      {showKeywordPanel && (
        <Card className="p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-medium flex items-center gap-1.5">
              <Tag className="h-3.5 w-3.5" />
              关键词定时搜索管理
            </h3>
            <Button variant="ghost" size="sm" className="h-6" onClick={() => setShowKeywordPanel(false)}>
              <X className="h-3 w-3" />
            </Button>
          </div>

          {/* Add new */}
          <div className="flex gap-2">
            <Input
              className="h-8 text-xs flex-1"
              placeholder="输入新关键词..."
              value={newKeyword}
              onChange={(e) => setNewKeyword(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && newKeyword.trim()) {
                  addKeywordMut.mutate({ keyword: newKeyword.trim(), schedule_minutes: newScheduleMinutes, search_publish_days: newPublishDays })
                }
              }}
            />
            <div className="flex items-center gap-1">
              <Input
                type="number"
                className="h-8 text-xs w-20"
                min={5}
                value={newScheduleMinutes}
                onChange={(e) => setNewScheduleMinutes(Math.max(5, Number(e.target.value) || 5))}
              />
              <span className="text-[10px] text-muted-foreground whitespace-nowrap">分钟</span>
            </div>
            <select
              className="h-8 text-xs bg-muted border rounded px-2"
              value=""
              onChange={(e) => { if (e.target.value) setNewScheduleMinutes(Number(e.target.value)) }}
            >
              <option value="" disabled>快捷</option>
              <option value={5}>5分钟</option>
              <option value={15}>15分钟</option>
              <option value={30}>30分钟</option>
              <option value={60}>1小时</option>
              <option value={360}>6小时</option>
              <option value={720}>12小时</option>
              <option value={1440}>24小时</option>
            </select>
            <select
              className="h-8 text-xs bg-muted border rounded px-2"
              value={newPublishDays}
              onChange={(e) => setNewPublishDays(Number(e.target.value))}
            >
              <option value={0}>不限时间</option>
              <option value={1}>1天内</option>
              <option value={2}>2天内</option>
              <option value={3}>3天内</option>
              <option value={7}>7天内</option>
              <option value={15}>15天内</option>
              <option value={30}>30天内</option>
              <option value={60}>60天内</option>
              <option value={90}>90天内</option>
              <option value={150}>150天内</option>
            </select>
            <Button
              size="sm"
              className="h-8 text-xs"
              onClick={() => newKeyword.trim() && addKeywordMut.mutate({ keyword: newKeyword.trim(), schedule_minutes: newScheduleMinutes, search_publish_days: newPublishDays })}
              disabled={!newKeyword.trim() || addKeywordMut.isPending}
            >
              <Plus className="h-3 w-3 mr-0.5" />
              添加
            </Button>
          </div>

          {/* Keyword list */}
          {monitoredKeywords.length > 0 ? (
            <div className="space-y-1">
              {monitoredKeywords.map((kw: any) => {
                const scheduleMin = kw.schedule_minutes || 720
                const scheduleLabel = scheduleMin >= 60 ? `${(scheduleMin / 60).toFixed(0)}h` : `${scheduleMin}min`
                const utc = (iso: string) => iso.endsWith("Z") ? iso : iso + "Z"
                const fmtTime = (iso: string) => new Date(utc(iso)).toLocaleString("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" })
                const nextAt = kw.next_search_at ? fmtTime(kw.next_search_at) : null
                const isOverdue = kw.next_search_at && new Date(utc(kw.next_search_at)) < new Date()
                return (
                  <div key={kw.id} className="group rounded-md border border-border/50 px-3 py-2 hover:bg-muted/30 transition-colors">
                    <div className="flex items-center gap-2 text-xs">
                      <Badge
                        variant="outline"
                        className="cursor-pointer hover:bg-primary/10 text-[11px] shrink-0"
                        onClick={() => handleKeywordClick(kw.keyword)}
                      >
                        {kw.keyword}
                      </Badge>
                      {kw.keyword_source && kw.keyword_source !== "manual" && (
                        <Badge variant="secondary" className="text-[9px] py-0 px-1 gap-0.5">
                          <Bot className="h-2 w-2" /> AI
                        </Badge>
                      )}
                      {kw.keyword_category && (
                        <span className={cn(
                          "text-[9px] px-1.5 py-0 rounded",
                          kw.keyword_category === "core" ? "bg-blue-500/15 text-blue-400" :
                          kw.keyword_category === "longtail" ? "bg-green-500/15 text-green-400" :
                          kw.keyword_category === "competitive" ? "bg-amber-500/15 text-amber-400" :
                          "bg-muted text-muted-foreground"
                        )}>
                          {kw.keyword_category === "core" ? "核心" :
                           kw.keyword_category === "longtail" ? "长尾" :
                           kw.keyword_category === "competitive" ? "竞品" : kw.keyword_category}
                        </span>
                      )}
                      <span className="text-muted-foreground/50 text-[10px]">每{scheduleLabel}</span>
                      {(kw.search_publish_days || 0) > 0 && (
                        <span className="text-muted-foreground/50 text-[10px]">{kw.search_publish_days}天内</span>
                      )}
                      <div className="ml-auto flex items-center gap-1.5">
                        <select
                          className="h-5 text-[10px] bg-muted border rounded px-1 opacity-0 group-hover:opacity-100 transition-opacity"
                          value={kw.search_publish_days || 0}
                          onChange={(e) => updateKeywordMut.mutate({
                            id: kw.id,
                            data: { keyword: kw.keyword, is_active: kw.is_active, schedule_minutes: kw.schedule_minutes || 720, search_publish_days: Number(e.target.value) }
                          })}
                        >
                          <option value={0}>不限</option>
                          <option value={1}>1天</option>
                          <option value={3}>3天</option>
                          <option value={7}>7天</option>
                          <option value={30}>30天</option>
                          <option value={90}>90天</option>
                        </select>
                        <button
                          className={cn(
                            "text-[10px] px-1.5 py-0.5 rounded transition-colors",
                            kw.is_active ? "text-green-400 bg-green-500/10" : "text-muted-foreground bg-muted"
                          )}
                          onClick={() => updateKeywordMut.mutate({
                            id: kw.id,
                            data: { keyword: kw.keyword, is_active: !kw.is_active, schedule_minutes: kw.schedule_minutes || 720, search_publish_days: kw.search_publish_days || 0 }
                          })}
                        >
                          {kw.is_active ? "已启用" : "已暂停"}
                        </button>
                        <button
                          className="text-muted-foreground hover:text-destructive opacity-0 group-hover:opacity-100 transition-opacity"
                          onClick={() => deleteKeywordMut.mutate(kw.id)}
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                    <div className="flex items-center gap-3 mt-1 text-[10px] text-muted-foreground/60">
                      {kw.last_searched_at ? (
                        <span className="flex items-center gap-1">
                          {kw.last_search_success === false ? (
                            <><AlertTriangle className="h-2.5 w-2.5 text-red-400" />
                              <span className="text-red-400">上次失败</span>
                              <span>{fmtTime(kw.last_searched_at)}</span></>
                          ) : (
                            <><CheckCircle2 className="h-2.5 w-2.5 text-green-400" />
                              <span>上次 {fmtTime(kw.last_searched_at)}</span>
                              {kw.last_search_video_count > 0 && (
                                <span className="text-green-400">{kw.last_search_video_count}条视频 / {kw.last_search_author_count}位作者</span>
                              )}</>
                          )}
                        </span>
                      ) : (
                        <span className="flex items-center gap-1">
                          <Clock className="h-2.5 w-2.5" /> 尚未执行
                        </span>
                      )}
                      <span className="text-muted-foreground/30">|</span>
                      {kw.is_active ? (
                        nextAt ? (
                          <span className={cn("flex items-center gap-1", isOverdue && "text-amber-400")}>
                            <Timer className="h-2.5 w-2.5" />
                            {isOverdue ? "等待执行" : `下次 ${nextAt}`}
                          </span>
                        ) : (
                          <span className="flex items-center gap-1 text-amber-400">
                            <Timer className="h-2.5 w-2.5" /> 等待首次执行
                          </span>
                        )
                      ) : (
                        <span className="flex items-center gap-1">
                          <Clock className="h-2.5 w-2.5" /> 已暂停
                        </span>
                      )}
                      {(kw.discovered_author_count > 0) && (
                        <>
                          <span className="text-muted-foreground/30">|</span>
                          <span className="flex items-center gap-0.5">
                            <TrendingUp className="h-2.5 w-2.5" />
                            累计发现 {kw.discovered_author_count}人
                            {kw.high_match_author_count > 0 && (
                              <span className="text-green-400">({kw.high_match_author_count}匹配)</span>
                            )}
                          </span>
                        </>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground text-center py-2">
              暂无监控关键词，添加后系统会定时搜索并分析对标账号
            </p>
          )}
        </Card>
      )}

      {/* Suggestions now shown as inline dropdown under search input */}

      {/* ── Related Keywords (extracted from search results first page) ── */}
      {searchTriggered && relatedKeywords.length > 0 && (
        <Card className="p-4">
          <p className="text-xs font-medium text-muted-foreground mb-2 flex items-center gap-1">
            <Sparkles className="h-3 w-3" />
            相关推荐词
          </p>
          <div className="flex flex-wrap gap-2">
            {relatedKeywords.map((rel: string) => (
              <Badge
                key={rel}
                variant="outline"
                className="cursor-pointer hover:bg-cyan-500/10 border-cyan-500/30 text-cyan-400 transition-colors text-xs"
                onClick={() => handleKeywordClick(rel)}
              >
                {rel}
              </Badge>
            ))}
          </div>
        </Card>
      )}

      {/* ── Fallback Recommended Keywords (when no input) ── */}
      {!searchTriggered && debouncedKw.length < 2 && (recommendedKw?.author_tags?.length > 0 || recommendedKw?.trending_hashtags?.length > 0) && (
        <Card className="p-4">
          <p className="text-sm font-medium mb-2">推荐搜索</p>
          <div className="flex flex-wrap gap-2">
            {recommendedKw?.author_tags?.slice(0, 8).map((tag: string) => (
              <Badge
                key={tag}
                variant="outline"
                className="cursor-pointer hover:bg-primary/10 transition-colors text-xs"
                onClick={() => handleKeywordClick(tag)}
              >
                {tag}
              </Badge>
            ))}
            {recommendedKw?.trending_hashtags?.slice(0, 12).map((ht: any) => (
              <Badge
                key={ht.tag}
                variant="outline"
                className="cursor-pointer hover:bg-primary/10 transition-colors text-xs"
                onClick={() => handleKeywordClick(ht.tag)}
              >
                #{ht.tag}
                <span className="text-muted-foreground ml-1 text-[10px]">{ht.count}</span>
              </Badge>
            ))}
          </div>
        </Card>
      )}

      {/* ── Tabs + Local Filters ── */}
      {searchTriggered && (
        <div className="space-y-3">
          {/* Video Filter Bar */}
          {(totalRaw > 0 || isStreaming) && (
            <VideoFilterBar
              sortField={sortField}
              sortOrder={sortOrder}
              filters={filters}
              totalCount={totalRaw}
              filteredCount={totalFiltered}
              isStreaming={isStreaming}
              hasActiveFilters={hasActiveFilters}
              onSortChange={(field, order) => {
                setSortField(field)
                setSortOrder(order)
              }}
              onFiltersChange={setFilters}
            />
          )}

        </div>
      )}


      {/* ── Initial Loading (with elapsed timer for user feedback) ── */}
      {isStreaming && streamPage === 0 && streamItems.length === 0 && (
        <InitialLoadingIndicator onCancel={handleCancelStream} />
      )}

      {/* ── Empty / Error ── */}
      {!isStreaming && searchTriggered && streamDone && totalRaw === 0 && !streamError && (
        <EmptySearchDiagnostic onRetry={handleRetry} />
      )}

      {/* Filter empty state */}
      {!isStreaming && totalRaw > 0 && totalFiltered === 0 && hasActiveFilters && (
        <div className="text-center py-12 text-muted-foreground">
          <Filter className="h-8 w-8 mx-auto mb-3 opacity-30" />
          <p className="text-sm">当前筛选条件下没有匹配的结果</p>
          <Button variant="outline" size="sm" className="mt-3 gap-1.5" onClick={clearFilters}>
            清除筛选
          </Button>
        </div>
      )}

      {streamError && (
        <div className="text-center py-16 text-muted-foreground">
          {cooldownRemaining > 0 ? (
            <>
              <Clock className="h-10 w-10 mx-auto mb-3 text-amber-400/70" />
              <p className="font-medium text-amber-400">搜索冷却中</p>
              <p className="text-sm mt-1">冷却结束后将自动重新搜索</p>
              <div className="mt-4 inline-flex items-center gap-2 px-4 py-2 rounded-full bg-amber-400/10 border border-amber-400/20">
                <div className="h-2 w-2 rounded-full bg-amber-400 animate-pulse" />
                <span className="text-lg font-mono font-bold text-amber-400">{cooldownRemaining}s</span>
              </div>
            </>
          ) : streamError.includes("冷却") || streamError.includes("429") ? null : (
            <>
              <AlertTriangle className="h-10 w-10 mx-auto mb-3 text-destructive/50" />
              <p className="font-medium">搜索请求失败</p>
              <p className="text-sm mt-1">{streamError}</p>
              <Button
                variant="outline"
                size="sm"
                className="mt-4 gap-1.5"
                onClick={() => { smClearError(); handleRetry(); }}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                重新搜索
              </Button>
            </>
          )}
        </div>
      )}

      {/* ── Captcha Verification Dialog ── */}
      {showCaptchaDialog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <div className="bg-card border rounded-xl shadow-2xl w-full max-w-md mx-4 overflow-hidden">
            {/* Header */}
            <div className="flex items-center justify-between px-5 py-4 border-b bg-muted/30">
              <div className="flex items-center gap-2">
                <div className={cn(
                  "h-2 w-2 rounded-full",
                  captchaStatus === "waiting_user" || captchaStatus === "waiting_user_login" ? "bg-amber-400 animate-pulse" :
                  captchaStatus === "solved" ? "bg-green-400" :
                  captchaStatus === "searching" ? "bg-primary animate-pulse" :
                  captchaStatus === "error" || captchaStatus === "timeout" ? "bg-red-400" :
                  "bg-blue-400 animate-pulse"
                )} />
                <h3 className="font-semibold text-sm">
                  {captchaStatus === "solved" ? "验证通过" :
                   captchaStatus === "searching" ? "搜索中..." :
                   captchaStatus === "error" || captchaStatus === "timeout" ? "验证失败" :
                   captchaStatus === "waiting_user_login" ? "等待手机登录" :
                   "需要手动验证"}
                </h3>
              </div>
              <button
                onClick={handleCloseCaptchaDialog}
                className="text-muted-foreground hover:text-foreground transition-colors"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* Body */}
            <div className="px-5 py-5 space-y-4">
              {captchaStatus === "idle" && (
                <>
                  <div className="flex items-start gap-3">
                    <AlertTriangle className="h-5 w-5 text-amber-400 shrink-0 mt-0.5" />
                    <div className="space-y-1.5 text-sm">
                      <p className="font-medium">抖音搜索触发了反爬验证</p>
                      <p className="text-muted-foreground">
                        点击下方按钮将打开一个浏览器窗口。可能需要完成多个步骤：
                      </p>
                      <div className="text-xs text-muted-foreground bg-muted/40 rounded-lg p-2.5 space-y-0.5">
                        <p>1. 滑动/旋转验证码</p>
                        <p>2. 手机号 + 短信验证码登录（如需要）</p>
                        <p>所有步骤完成后，系统会自动捕获 Cookie 并重新搜索</p>
                      </div>
                    </div>
                  </div>
                  <Button className="w-full gap-2" onClick={handleStartCaptchaVerify}>
                    <Zap className="h-4 w-4" />
                    打开验证窗口
                  </Button>
                </>
              )}

              {captchaStatus === "browser_opening" && (
                <div className="flex items-center gap-3 text-sm">
                  <Loader2 className="h-5 w-5 animate-spin text-blue-400 shrink-0" />
                  <p>{captchaMessage}</p>
                </div>
              )}

              {captchaStatus === "waiting_user" && (
                <div className="space-y-3">
                  <div className="flex items-start gap-3 text-sm">
                    <div className="h-5 w-5 rounded-full border-2 border-amber-400 border-t-transparent animate-spin shrink-0 mt-0.5" />
                    <div className="space-y-1">
                      <p className="font-medium text-amber-400">等待验证码验证</p>
                      <p className="text-muted-foreground">{captchaMessage}</p>
                    </div>
                  </div>
                  <div className="bg-muted/40 rounded-lg p-3 text-xs space-y-1 text-muted-foreground">
                    <p>1. 在弹出的浏览器窗口中找到验证码</p>
                    <p>2. 完成滑动/旋转验证</p>
                    <p>3. 如果之后还需要登录，请继续完成</p>
                    <p>4. 全部通过后系统会自动捕获 Cookie</p>
                  </div>
                </div>
              )}

              {captchaStatus === "waiting_user_login" && (
                <div className="space-y-3">
                  <div className="flex items-start gap-3 text-sm">
                    <div className="h-5 w-5 rounded-full border-2 border-amber-400 border-t-transparent animate-spin shrink-0 mt-0.5" />
                    <div className="space-y-1">
                      <p className="font-medium text-amber-400">等待手机验证码登录</p>
                      <p className="text-muted-foreground">{captchaMessage}</p>
                    </div>
                  </div>
                  <div className="bg-muted/40 rounded-lg p-3 text-xs space-y-1 text-muted-foreground">
                    <p className="font-medium text-foreground/70">请在浏览器窗口中：</p>
                    <p>1. 输入手机号码</p>
                    <p>2. 点击获取验证码</p>
                    <p>3. 输入收到的短信验证码</p>
                    <p>4. 点击登录</p>
                    <p className="text-green-400/80 pt-1">登录成功后系统将自动捕获 Cookie 并重新搜索</p>
                  </div>
                </div>
              )}

              {captchaStatus === "solved" && (
                <div className="flex items-center gap-3 text-sm">
                  <CheckCircle2 className="h-5 w-5 text-green-400 shrink-0" />
                  <div>
                    <p className="font-medium text-green-400">所有验证已通过！</p>
                    <p className="text-muted-foreground text-xs mt-0.5">Cookie 已自动捕获保存，正在同一浏览器中搜索...</p>
                  </div>
                </div>
              )}

              {captchaStatus === "searching" && (
                <div className="flex items-center gap-3 text-sm">
                  <Loader2 className="h-5 w-5 animate-spin text-primary shrink-0" />
                  <div>
                    <p className="font-medium text-primary">正在搜索...</p>
                    <p className="text-muted-foreground text-xs mt-0.5">
                      使用已验证的浏览器直接搜索，结果将实时显示在页面中
                    </p>
                  </div>
                </div>
              )}

              {(captchaStatus === "error" || captchaStatus === "timeout") && (
                <div className="space-y-3">
                  <div className="flex items-start gap-3 text-sm">
                    <AlertTriangle className="h-5 w-5 text-red-400 shrink-0 mt-0.5" />
                    <div>
                      <p className="font-medium text-red-400">
                        {captchaStatus === "timeout" ? "验证超时" : "验证失败"}
                      </p>
                      <p className="text-muted-foreground text-xs mt-0.5">{captchaMessage}</p>
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <Button variant="outline" size="sm" className="flex-1 gap-1.5" onClick={handleStartCaptchaVerify}>
                      <RefreshCw className="h-3.5 w-3.5" />
                      重试
                    </Button>
                    <Button variant="ghost" size="sm" className="flex-1" onClick={handleCloseCaptchaDialog}>
                      关闭
                    </Button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ── Insights Bar: High-freq Authors + SEO Keywords (above results) ── */}
      {!isStreaming && streamDone && allVideoItems.length > 0 && (() => {
        const highFreq = Array.from(authorFrequencyMap.entries())
          .filter(([_, v]) => v.count >= 2)
          .sort((a, b) => b[1].count - a[1].count)
          .slice(0, 12)
        const hasInsights = highFreq.length > 0 || (suggestionsData?.sug_list?.length > 0) || relatedKeywords.length > 0 || liveHashtags.length > 0 || liveDescKeywords.length > 0
        if (!hasInsights) return null

        return (
          <div className="bg-muted/30 border rounded-lg p-3 space-y-2.5">
            {/* High-freq authors row */}
            {highFreq.length > 0 && (
              <div className="flex items-start gap-2">
                <span className="text-[10px] text-muted-foreground font-medium shrink-0 pt-0.5 flex items-center gap-1">
                  <Sparkles className="h-3 w-3 text-amber-400" />
                  高频作者
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {highFreq.map(([secUid, info]) => (
                    <Badge
                      key={secUid}
                      variant="outline"
                      className={cn(
                        "text-[10px] cursor-pointer hover:bg-primary/10 transition-colors gap-0.5 py-0",
                        info.count >= 4 ? "border-amber-500/40 text-amber-400" : "border-primary/30 text-primary"
                      )}
                      onClick={() => window.open(`https://www.douyin.com/user/${secUid}`, "_blank")}
                    >
                      {info.nickname}
                      <span className="bg-primary/20 text-primary rounded px-1 text-[9px]">{info.count}</span>
                    </Badge>
                  ))}
                </div>
              </div>
            )}

            {/* SEO keywords row */}
            {(suggestionsData?.sug_list?.length > 0 || relatedKeywords.length > 0 || liveHashtags.length > 0 || liveDescKeywords.length > 0) && (
              <div className="flex items-start gap-2">
                <button
                  className="text-[10px] text-muted-foreground font-medium shrink-0 pt-0.5 flex items-center gap-1 hover:text-primary transition-colors"
                  onClick={() => setShowSeoPanel(!showSeoPanel)}
                >
                  <Tag className="h-3 w-3 text-primary" />
                  关键词洞察
                  <ChevronDown className={cn("h-2.5 w-2.5 transition-transform", showSeoPanel && "rotate-180")} />
                </button>
                {!showSeoPanel ? (
                  <div className="flex flex-wrap gap-1 overflow-hidden max-h-5">
                    {liveHashtags.slice(0, 4).map((h) => (
                      <span key={"h-" + h.tag} className="text-[10px] text-amber-400/70 bg-amber-500/5 rounded px-1.5 py-0">#{h.tag} <span className="opacity-60">{h.count}</span></span>
                    ))}
                    {liveDescKeywords.slice(0, 4).map((k) => (
                      <span key={"w-" + k.word} className="text-[10px] text-muted-foreground/70 bg-muted rounded px-1.5 py-0">{k.word} <span className="opacity-50">x{k.count}</span></span>
                    ))}
                    <span className="text-[9px] text-muted-foreground/40">点击展开</span>
                  </div>
                ) : (
                  <div className="flex-1 space-y-2">
                    {/* High-freq hashtags from live results */}
                    {liveHashtags.length > 0 && (
                      <div className="space-y-1">
                        <p className="text-[9px] text-muted-foreground/60 font-medium">高频话题标签 ({liveHashtags.length})</p>
                        <div className="flex flex-wrap gap-1.5">
                          {liveHashtags.slice(0, 30).map((h) => (
                            <Badge
                              key={"h-" + h.tag}
                              variant="outline"
                              className={cn(
                                "text-[10px] cursor-pointer transition-all gap-0.5 py-0",
                                seoExcluded.has(h.tag)
                                  ? "opacity-30 line-through"
                                  : "hover:bg-amber-500/10 border-amber-500/30 text-amber-400"
                              )}
                              onClick={() => setSeoExcluded(prev => { const n = new Set(prev); n.has(h.tag) ? n.delete(h.tag) : n.add(h.tag); return n })}
                            >
                              #{h.tag}
                              <span className="text-[9px] opacity-60">{h.count}</span>
                            </Badge>
                          ))}
                        </div>
                      </div>
                    )}
                    {/* High-freq description keywords from live results */}
                    {liveDescKeywords.length > 0 && (
                      <div className="space-y-1">
                        <p className="text-[9px] text-muted-foreground/60 font-medium">视频描述高频词 ({liveDescKeywords.length})</p>
                        <div className="flex flex-wrap gap-1.5">
                          {liveDescKeywords.slice(0, 25).map((k) => (
                            <Badge
                              key={"w-" + k.word}
                              variant="outline"
                              className={cn(
                                "text-[10px] cursor-pointer transition-all gap-0.5 py-0",
                                seoExcluded.has(k.word)
                                  ? "opacity-30 line-through"
                                  : "hover:bg-muted border-border"
                              )}
                              onClick={() => setSeoExcluded(prev => { const n = new Set(prev); n.has(k.word) ? n.delete(k.word) : n.add(k.word); return n })}
                            >
                              {k.word}
                              <span className="text-[9px] opacity-50">x{k.count}</span>
                            </Badge>
                          ))}
                        </div>
                      </div>
                    )}
                    {/* Search suggestions */}
                    {(suggestionsData?.sug_list?.length > 0 || relatedKeywords.length > 0) && (
                      <div className="space-y-1">
                        <p className="text-[9px] text-muted-foreground/60 font-medium">搜索建议</p>
                        <div className="flex flex-wrap gap-1.5">
                          {(suggestionsData?.sug_list || []).map((w: string) => (
                            <Badge
                              key={"s-" + w}
                              variant="outline"
                              className={cn(
                                "text-[10px] cursor-pointer transition-all gap-0.5 py-0",
                                seoExcluded.has(w) ? "opacity-30 line-through" : "hover:bg-primary/10"
                              )}
                              onClick={() => setSeoExcluded(prev => { const n = new Set(prev); n.has(w) ? n.delete(w) : n.add(w); return n })}
                            >
                              {w}
                            </Badge>
                          ))}
                          {relatedKeywords.map((w: string) => (
                            <Badge
                              key={"r-" + w}
                              variant="outline"
                              className={cn(
                                "text-[10px] cursor-pointer transition-all gap-0.5 py-0 border-cyan-500/30 text-cyan-400",
                                seoExcluded.has(w) ? "opacity-30 line-through" : "hover:bg-cyan-500/10"
                              )}
                              onClick={() => setSeoExcluded(prev => { const n = new Set(prev); n.has(w) ? n.delete(w) : n.add(w); return n })}
                            >
                              {w}
                            </Badge>
                          ))}
                        </div>
                      </div>
                    )}
                    <div className="flex items-center gap-2">
                      <p className="text-[9px] text-muted-foreground/50">点击关键词排除/恢复</p>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="h-5 text-[10px] gap-0.5 px-1.5"
                        onClick={async () => {
                          const allWords: string[] = []
                          for (const h of liveHashtags) { if (!seoExcluded.has(h.tag)) allWords.push("#" + h.tag) }
                          for (const k of liveDescKeywords) { if (!seoExcluded.has(k.word)) allWords.push(k.word) }
                          for (const w of (suggestionsData?.sug_list || [])) { if (!seoExcluded.has(w)) allWords.push(w) }
                          for (const w of relatedKeywords) { if (!seoExcluded.has(w)) allWords.push(w) }
                          const text = allWords.join("，")
                          if (text) { await navigator.clipboard.writeText(text); toast.success(`已复制 ${allWords.length} 个关键词`) }
                        }}
                      >
                        <Copy className="h-2.5 w-2.5" />
                        复制全部
                      </Button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        )
      })()}

      {/* ── Video / General Results ── */}
      {filteredVideoItems.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-5">
          {filteredVideoItems.map((video: any, idx: number) => (
            <VideoCard
              key={video.id || idx}
              video={video}
            />
          ))}
        </div>
      )}

      {/* User Results removed – Playwright only supports video search */}

      {/* ── Post-search funnel progress ── */}
      {ss.postProgress && ss.postProgress.status === "running" && !isStreaming && streamDone && (
        <div className="mx-auto max-w-xl my-3 px-4 py-2.5 rounded-lg border border-primary/20 bg-primary/5">
          <div className="flex items-center gap-2 text-xs text-primary">
            <Loader2 className="h-3.5 w-3.5 animate-spin shrink-0" />
            <span className="truncate font-medium">{ss.postProgress.label}</span>
            <span className="text-muted-foreground shrink-0 ml-auto">
              [{ss.postProgress.step}/{ss.postProgress.total_steps}]
            </span>
          </div>
          <div className="mt-1.5 h-1 rounded-full bg-muted overflow-hidden">
            <div
              className="h-full bg-primary transition-all duration-500 ease-out"
              style={{ width: `${Math.round((ss.postProgress.step / ss.postProgress.total_steps) * 100)}%` }}
            />
          </div>
        </div>
      )}

      {/* ── Footer ── */}
      {!isStreaming && streamDone && displayItems.length > 0 && (
        <div className="text-center py-4">
          <span className="text-xs text-muted-foreground/60">
            - 共 {totalRaw} 条结果{hasActiveFilters ? `，筛选显示 ${totalFiltered} 条` : ""}，搜索完成 -
          </span>
        </div>
      )}

      {/* ── Video Detail Sheet ── */}
      <VideoDetailSheet
        video={selectedVideo}
        onClose={() => setSelectedVideo(null)}
        onAddAuthor={(secUid) => {
          const author = selectedVideo?.author
          addVideoAuthorMut.mutate({
            secUid,
            hints: {
              nickname: author?.nickname || "",
              avatar_url: author?.avatar_url || author?.avatar_thumb?.url_list?.[0] || "",
              follower_count: author?.follower_count || 0,
            },
          })
        }}
        onRemoveAuthor={(secUid) => removeAuthorMut.mutate({ secUid })}
        isAdding={addVideoAuthorMut.isPending}
        isRemoving={removeAuthorMut.isPending}
      />
    </div>
  )
}


// VideoDetailSheet is now imported from @/components/videos/VideoDetailSheet


// ── Sub Components ──

function UserResultCard({
  user,
  onAddAuthor,
  onRemoveAuthor,
  isAdding,
  isRemoving,
}: {
  user: any
  onAddAuthor: (secUid: string) => void
  onRemoveAuthor: (secUid: string) => void
  isAdding: boolean
  isRemoving: boolean
}) {
  const monitored = user.is_monitored

  return (
    <Card className="p-5 hover:border-primary/30 transition-colors">
      <div className="flex items-start gap-3.5">
        <div className="w-14 h-14 rounded-full bg-muted overflow-hidden flex-shrink-0">
          {user.avatar_url ? (
            <img src={user.avatar_url} alt={user.nickname} className="w-full h-full object-cover" />
          ) : (
            <div className="w-full h-full flex items-center justify-center">
              <Users className="h-6 w-6 text-muted-foreground" />
            </div>
          )}
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <h3 className="font-medium truncate text-base">{user.nickname || "Unknown"}</h3>
            {user.custom_verify && (
              <Badge variant="outline" className="text-xs py-0 shrink-0 border-blue-500/40 text-blue-400">
                {user.custom_verify.slice(0, 8)}
              </Badge>
            )}
          </div>
          <p className="text-sm text-muted-foreground truncate mt-0.5">
            {user.unique_id ? `@${user.unique_id}` : user.signature?.slice(0, 40) || ""}
          </p>
          {user.signature && (
            <p className="text-xs text-muted-foreground/70 line-clamp-2 mt-1">{user.signature}</p>
          )}
        </div>
      </div>

      <div className="grid grid-cols-3 gap-3 mt-4 text-center">
        <div>
          <p className="text-base font-semibold">{formatCount(user.follower_count)}</p>
          <p className="text-xs text-muted-foreground mt-0.5">粉丝</p>
        </div>
        <div>
          <p className="text-base font-semibold">{user.aweme_count || 0}</p>
          <p className="text-xs text-muted-foreground mt-0.5">作品</p>
        </div>
        <div>
          <p className="text-base font-semibold">{formatCount(user.total_favorited)}</p>
          <p className="text-xs text-muted-foreground mt-0.5">获赞</p>
        </div>
      </div>

      <div className="flex gap-2 mt-4 pt-3 border-t">
        {monitored ? (
          <Button
            size="sm"
            variant="outline"
            className="flex-1 h-8 border-green-500/30 text-green-400 hover:border-destructive/30 hover:text-destructive hover:bg-destructive/5 group/btn"
            onClick={() => onRemoveAuthor(user.sec_uid)}
            disabled={isRemoving}
          >
            <span className="group-hover/btn:hidden flex items-center">
              <CheckCircle2 className="h-3.5 w-3.5 mr-1" />已在监控列表
            </span>
            <span className="hidden group-hover/btn:flex items-center">
              <UserMinus className="h-3.5 w-3.5 mr-1" />取消监控
            </span>
          </Button>
        ) : (
          <Button
            size="sm"
            className="flex-1 h-8"
            onClick={() => onAddAuthor(user.sec_uid)}
            disabled={isAdding}
          >
            <UserPlus className="h-3.5 w-3.5 mr-1" />添加到监控
          </Button>
        )}
        <Button
          size="sm"
          variant="outline"
          className="h-8"
          onClick={() => window.open(`https://www.douyin.com/user/${user.sec_uid}`, "_blank")}
        >
          <ExternalLink className="h-3.5 w-3.5" />
        </Button>
      </div>
    </Card>
  )
}
