import { useState, useEffect } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "react-router-dom"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import {
  Trophy, Users, Loader2, ExternalLink, UserPlus,
  ArrowUpDown, Sparkles, Eye, Zap, Target, Search,
  ChevronLeft, ChevronRight, CheckSquare, Square,
} from "lucide-react"
import { discoveryApi, authorsApi, authorDiscoveryConfigApi } from "@/lib/api"
import { formatCount } from "@/lib/utils"
import { toast } from "sonner"
import { cn } from "@/lib/utils"

const CONTENT_TYPE_TABS = [
  { key: "", label: "全部", icon: Users },
  { key: "marketing", label: "营销类", icon: Target },
  { key: "ip_building", label: "IP类", icon: Sparkles },
  { key: "traffic", label: "流量类", icon: Zap },
]

const CONTENT_TYPE_MAP: Record<string, { text: string; color: string }> = {
  marketing: { text: "营销", color: "text-orange-400 border-orange-500/40 bg-orange-500/10" },
  ip_building: { text: "IP", color: "text-purple-400 border-purple-500/40 bg-purple-500/10" },
  traffic: { text: "流量", color: "text-cyan-400 border-cyan-500/40 bg-cyan-500/10" },
}

const FUNNEL_TABS = [
  { key: "", label: "全部" },
  { key: "true", label: "监控推荐" },
  { key: "false", label: "未推荐" },
]

const QUALITY_TABS = [
  { key: "", label: "全部评级" },
  { key: "true", label: "有优质作品" },
]

const SORT_OPTIONS = [
  { value: "total_appearances", label: "出现频次" },
  { value: "follower_count", label: "粉丝数" },
  { value: "aweme_count", label: "作品数" },
  { value: "total_favorited", label: "获赞数" },
]

export default function DiscoveredAuthors() {
  const queryClient = useQueryClient()
  const [contentType, setContentType] = useState<string>("")
  const [hasQuality, setHasQuality] = useState<string>("")
  const [autoSelected, setAutoSelected] = useState<string>("")
  const [sortBy, setSortBy] = useState("total_appearances")
  const [page, setPage] = useState(1)
  const [selectedAuthor, setSelectedAuthor] = useState<string | null>(null)
  const [checkedUids, setCheckedUids] = useState<Set<string>>(new Set())
  const pageSize = 20

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["discovered-authors", contentType, hasQuality, autoSelected, sortBy, page],
    queryFn: () =>
      discoveryApi.listDiscoveredAuthors({
        ...(contentType ? { content_type: contentType } : {}),
        ...(hasQuality ? { has_quality: hasQuality } : {}),
        ...(autoSelected ? { auto_selected: autoSelected } : {}),
        sort_by: sortBy,
        page,
        page_size: pageSize,
      }),
    placeholderData: (prev) => prev,
    staleTime: 10_000,
  })

  const { data: authorDetail, isLoading: detailLoading } = useQuery({
    queryKey: ["discovered-author-detail", selectedAuthor],
    queryFn: () => discoveryApi.getDiscoveredAuthor(selectedAuthor!),
    enabled: !!selectedAuthor,
  })

  const [addingSecUid, setAddingSecUid] = useState<string | null>(null)

  const addAuthorMut = useMutation({
    mutationFn: ({ secUid, hints }: { secUid: string; hints?: { nickname?: string; avatar_url?: string; follower_count?: number } }) => {
      setAddingSecUid(secUid)
      return discoveryApi.addAuthor(secUid, undefined, hints)
    },
    onSuccess: (d) => {
      toast.success(d?.data?.nickname ? `已添加 ${d.data.nickname} 到监控` : "已添加到监控")
      queryClient.invalidateQueries({ queryKey: ["discovered-authors"] })
      queryClient.invalidateQueries({ queryKey: ["discovered-author-detail"] })
      queryClient.invalidateQueries({ queryKey: ["authors"] })
      setAddingSecUid(null)
    },
    onError: (e: Error) => {
      if (e.message?.includes("已在监控")) {
        toast.info("该博主已在监控列表中")
        queryClient.invalidateQueries({ queryKey: ["discovered-authors"] })
      } else {
        toast.error(e.message)
      }
      setAddingSecUid(null)
    },
  })

  // Manual evaluation
  const [evalTaskId, setEvalTaskId] = useState<string | null>(null)
  const [evalProgress, setEvalProgress] = useState<{
    done: number; total: number; percent: number; status: string; message: string
  } | null>(null)

  const manualEvalMut = useMutation({
    mutationFn: (sec_uids: string[]) =>
      discoveryApi.classifyAuthors({ sec_uids, force: false }),
    onSuccess: (data: any) => {
      toast.success(data?.message || "手动评价已启动")
      if (data?.task_id) {
        setEvalTaskId(data.task_id)
        setEvalProgress({ done: 0, total: data.classified || 0, percent: 0, status: "running", message: "启动中..." })
      }
      setCheckedUids(new Set())
    },
    onError: (err: Error) => toast.error(err.message),
  })

  useEffect(() => {
    if (!evalTaskId) return
    const interval = setInterval(async () => {
      try {
        const p = await discoveryApi.getTaskProgress(evalTaskId)
        if (p) {
          setEvalProgress({
            done: p.done || 0,
            total: p.total || 0,
            percent: p.percent || 0,
            status: p.status || "running",
            message: p.message || "",
          })
          if (p.status === "completed" || p.status === "failed") {
            clearInterval(interval)
            setEvalTaskId(null)
            queryClient.invalidateQueries({ queryKey: ["discovered-authors"] })
            if (p.status === "completed") {
              toast.success(p.message || "手动评价完成")
            }
            setTimeout(() => setEvalProgress(null), 5000)
          }
        }
      } catch {
        // ignore
      }
    }, 2000)
    return () => clearInterval(interval)
  }, [evalTaskId, queryClient])

  const items = data?.items || []
  const total = data?.total || 0
  const totalPages = Math.ceil(total / pageSize)

  const toggleCheck = (uid: string) => {
    setCheckedUids(prev => {
      const next = new Set(prev)
      if (next.has(uid)) next.delete(uid)
      else next.add(uid)
      return next
    })
  }

  const toggleAll = () => {
    if (checkedUids.size === items.length) {
      setCheckedUids(new Set())
    } else {
      setCheckedUids(new Set(items.map((a: any) => a.sec_uid)))
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Trophy className="h-5 w-5 text-amber-400" />
          <h1 className="text-xl font-bold">对标排行榜</h1>
          {total > 0 && (
            <Badge variant="secondary" className="text-xs">{total} 位作者</Badge>
          )}
          {isFetching && !isLoading && (
            <Loader2 className="h-3.5 w-3.5 animate-spin text-primary/60" />
          )}
          {(data?.evaluated_count || 0) > 0 && (
            <Badge variant="outline" className="text-[10px] text-emerald-400 border-emerald-500/30">
              已评价 {data.evaluated_count}
            </Badge>
          )}
        </div>
        <div className="flex items-center gap-2">
          {checkedUids.size > 0 && (
            <Button
              variant="default"
              size="sm"
              onClick={() => manualEvalMut.mutate(Array.from(checkedUids))}
              disabled={manualEvalMut.isPending || !!evalTaskId}
            >
              {(manualEvalMut.isPending || !!evalTaskId)
                ? <Loader2 className="h-3.5 w-3.5 mr-1.5 animate-spin" />
                : <Sparkles className="h-3.5 w-3.5 mr-1.5" />}
              手动评价 ({checkedUids.size})
            </Button>
          )}
        </div>
      </div>

      {/* Manual Evaluation Progress */}
      {evalProgress && (
        <div className="rounded-lg border p-3 space-y-2 bg-muted/30">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium flex items-center gap-1.5">
              <Loader2 className={cn("h-3 w-3",
                evalProgress.status === "running" ? "animate-spin text-primary" :
                evalProgress.status === "completed" ? "text-emerald-400" : "text-red-400"
              )} />
              {evalProgress.status === "completed" ? "评价完成" :
               evalProgress.status === "failed" ? "评价失败" :
               `正在评价 ${evalProgress.done}/${evalProgress.total} 位作者`}
            </span>
            <span className="text-muted-foreground">{evalProgress.percent.toFixed(0)}%</span>
          </div>
          <div className="w-full h-2 rounded-full bg-muted overflow-hidden">
            <div
              className={cn(
                "h-full rounded-full transition-all duration-500",
                evalProgress.status === "completed" ? "bg-emerald-500" :
                evalProgress.status === "failed" ? "bg-red-500" : "bg-primary"
              )}
              style={{ width: `${Math.min(100, evalProgress.percent)}%` }}
            />
          </div>
          {evalProgress.message && (
            <p className="text-[10px] text-muted-foreground">{evalProgress.message}</p>
          )}
        </div>
      )}

      {/* Content Type Tabs */}
      <div className="flex items-center gap-1 bg-muted rounded-lg p-1">
        {CONTENT_TYPE_TABS.map((tab) => {
          const Icon = tab.icon
          return (
            <button
              key={tab.key}
              className={cn(
                "px-4 py-2 rounded-md text-sm font-medium transition-colors flex items-center gap-1.5",
                contentType === tab.key
                  ? "bg-background text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              )}
              onClick={() => { setContentType(tab.key); setPage(1) }}
            >
              <Icon className="h-3.5 w-3.5" />
              {tab.label}
            </button>
          )
        })}
      </div>

      {/* Filters Row */}
      <div className="flex items-center gap-4 flex-wrap">
        {/* Funnel Filter */}
        <div className="flex items-center gap-1 bg-muted rounded-lg p-1">
          {FUNNEL_TABS.map((tab) => (
            <button
              key={tab.key}
              className={cn(
                "px-3 py-1.5 rounded-md text-xs font-medium transition-colors",
                autoSelected === tab.key
                  ? "bg-background text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              )}
              onClick={() => { setAutoSelected(tab.key); setPage(1) }}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="w-px h-6 bg-border" />

        {/* Quality Filter */}
        <div className="flex items-center gap-1 bg-muted rounded-lg p-1">
          {QUALITY_TABS.map((tab) => (
            <button
              key={tab.key}
              className={cn(
                "px-3 py-1.5 rounded-md text-xs font-medium transition-colors",
                hasQuality === tab.key
                  ? "bg-background text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              )}
              onClick={() => { setHasQuality(tab.key); setPage(1) }}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="w-px h-6 bg-border" />

        {/* Sort */}
        <div className="flex items-center gap-1.5 flex-wrap">
          <ArrowUpDown className="h-3.5 w-3.5 text-muted-foreground" />
          {SORT_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              className={cn(
                "px-2.5 py-1 rounded text-xs transition-colors",
                sortBy === opt.value
                  ? "bg-primary/15 text-primary font-medium"
                  : "text-muted-foreground hover:text-foreground"
              )}
              onClick={() => { setSortBy(opt.value); setPage(1) }}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {/* Select-all row */}
      {items.length > 0 && (
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <button className="flex items-center gap-1 hover:text-foreground" onClick={toggleAll}>
            {checkedUids.size === items.length
              ? <CheckSquare className="h-3.5 w-3.5 text-primary" />
              : <Square className="h-3.5 w-3.5" />}
            {checkedUids.size === items.length ? "取消全选" : "全选当页"}
          </button>
          {checkedUids.size > 0 && (
            <span className="text-primary">已选 {checkedUids.size} 位</span>
          )}
          <span className="text-muted-foreground/60 ml-auto">
            搜索自动评价推荐的作者无需手动操作，未推荐可勾选后手动评价
          </span>
        </div>
      )}

      {/* Loading */}
      {isLoading && !data && (
        <div className="flex items-center justify-center py-16">
          <Loader2 className="h-8 w-8 animate-spin text-primary" />
        </div>
      )}

      {/* Empty */}
      {!isLoading && items.length === 0 && (
        <div className="text-center py-16 text-muted-foreground">
          <Search className="h-10 w-10 mx-auto mb-3 opacity-30" />
          <p className="font-medium">暂无发现的对标作者</p>
          <p className="text-sm mt-1">前往「智能发现」搜索关键词，系统将自动分析并发现对标账号</p>
        </div>
      )}

      {/* Author Cards Grid */}
      {items.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {items.map((author: any, idx: number) => (
            <AuthorCard
              key={author.sec_uid}
              author={author}
              rank={(page - 1) * pageSize + idx + 1}
              checked={checkedUids.has(author.sec_uid)}
              onToggleCheck={() => toggleCheck(author.sec_uid)}
              onSelect={() => setSelectedAuthor(author.sec_uid)}
              onAddMonitor={() => addAuthorMut.mutate({
                secUid: author.sec_uid,
                hints: {
                  nickname: author.nickname || "",
                  avatar_url: author.avatar_url || "",
                  follower_count: author.follower_count || 0,
                },
              })}
              isAdding={addingSecUid === author.sec_uid}
            />
          ))}
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-2 pt-2">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <span className="text-sm text-muted-foreground">第 {page} / {totalPages} 页</span>
          <Button variant="outline" size="sm" disabled={page >= totalPages} onClick={() => setPage(page + 1)}>
            <ChevronRight className="h-4 w-4" />
          </Button>
        </div>
      )}

      {/* Author Detail Panel */}
      {selectedAuthor && (
        <AuthorDetailPanel
          data={authorDetail}
          isLoading={detailLoading}
          onClose={() => setSelectedAuthor(null)}
          onAddMonitor={() => {
            const a = authorDetail?.author
            addAuthorMut.mutate({
              secUid: selectedAuthor,
              hints: {
                nickname: a?.nickname || "",
                avatar_url: a?.avatar_url || "",
                follower_count: a?.follower_count || 0,
              },
            })
          }}
          isAdding={addingSecUid === selectedAuthor}
        />
      )}
    </div>
  )
}


// ── Author Card ──

function AuthorCard({
  author, rank, checked, onToggleCheck, onSelect, onAddMonitor, isAdding,
}: {
  author: any; rank: number; checked: boolean
  onToggleCheck: () => void; onSelect: () => void
  onAddMonitor: () => void; isAdding: boolean
}) {
  const hasEval = (author.avg_content_score || 0) > 0

  return (
    <Card
      className={cn(
        "overflow-hidden hover:border-primary/30 transition-colors cursor-pointer",
        author.auto_selected && "border-emerald-500/20 ring-1 ring-emerald-500/5",
        checked && "ring-2 ring-primary/40",
      )}
      onClick={onSelect}
    >
      <div className="p-4 space-y-3">
        {/* Header */}
        <div className="flex items-start gap-3">
          {/* Checkbox */}
          <button
            className="mt-1 flex-shrink-0"
            onClick={(e) => { e.stopPropagation(); onToggleCheck() }}
          >
            {checked
              ? <CheckSquare className="h-4 w-4 text-primary" />
              : <Square className="h-4 w-4 text-muted-foreground/40 hover:text-muted-foreground" />}
          </button>

          {/* Rank */}
          <div className={cn(
            "w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0",
            rank <= 3 ? "bg-amber-500/20 text-amber-400" : "bg-muted text-muted-foreground"
          )}>
            {rank}
          </div>

          {/* Avatar */}
          <div className="w-10 h-10 rounded-full bg-muted overflow-hidden flex-shrink-0">
            {author.avatar_url ? (
              <img src={author.avatar_url} alt={author.nickname} className="w-full h-full object-cover" />
            ) : (
              <div className="w-full h-full flex items-center justify-center">
                <Users className="h-4 w-4 text-muted-foreground" />
              </div>
            )}
          </div>

          {/* Info */}
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-1.5 flex-wrap">
              <h3 className="font-medium text-sm truncate">{author.nickname || "Unknown"}</h3>
              {author.auto_selected && (
                <Badge className="text-[9px] py-0 px-1.5 shrink-0 text-emerald-400 border-emerald-500/40 bg-emerald-500/10">
                  推荐监控
                </Badge>
              )}
              {author.content_type_primary && CONTENT_TYPE_MAP[author.content_type_primary] && (
                <Badge className={cn("text-[9px] py-0 px-1.5 shrink-0", CONTENT_TYPE_MAP[author.content_type_primary].color)}>
                  {CONTENT_TYPE_MAP[author.content_type_primary].text}
                </Badge>
              )}
            </div>
            <p className="text-xs text-muted-foreground mt-0.5">
              粉丝 {formatCount(author.follower_count)} · 出现 {author.total_appearances} 次 · {author.keyword_count} 个关键词
            </p>
          </div>
        </div>

        {/* Quality Metrics */}
        <div className="flex items-center gap-3">
          <div className="text-center flex-shrink-0 w-14">
            {hasEval ? (
              <>
                <p className={cn(
                  "text-2xl font-bold",
                  (author.avg_content_score || 0) >= 7 ? "text-green-400" :
                  (author.avg_content_score || 0) >= 5 ? "text-blue-400" :
                  "text-muted-foreground"
                )}>
                  {(author.avg_content_score || 0).toFixed(1)}
                </p>
                <p className="text-[10px] text-muted-foreground">内容均分</p>
              </>
            ) : (
              <>
                <p className="text-lg font-medium text-muted-foreground/60">--</p>
                <p className="text-[10px] text-muted-foreground">待评价</p>
              </>
            )}
          </div>

          <div className="flex-1 space-y-1.5">
            {hasEval ? (
              <>
                <div className="flex items-center justify-between text-[10px]">
                  <span className="text-muted-foreground">优质作品</span>
                  <span className="text-emerald-400 font-medium">
                    {author.quality_work_count || 0} 个
                    {(author.quality_work_ratio || 0) > 0 && (
                      <span className="text-muted-foreground ml-1">
                        ({Math.round((author.quality_work_ratio || 0) * 100)}%)
                      </span>
                    )}
                  </span>
                </div>
                {(author.avg_effect_metric || 0) > 0 && (
                  <div className="flex items-center justify-between text-[10px]">
                    <span className="text-muted-foreground">效果指标</span>
                    <span className="text-primary font-medium">
                      {(author.avg_effect_metric || 0) < 1
                        ? ((author.avg_effect_metric || 0) * 100).toFixed(1) + '%'
                        : Math.round(author.avg_effect_metric || 0).toLocaleString()}
                    </span>
                  </div>
                )}
                {(author.funnel_score || 0) > 0 && (
                  <div className="flex items-center justify-between text-[10px]">
                    <span className="text-muted-foreground">漏斗得分</span>
                    <span className="text-amber-400 font-medium">
                      {Math.round(author.funnel_score || 0).toLocaleString()}
                    </span>
                  </div>
                )}
              </>
            ) : (
              <p className="text-xs text-muted-foreground/60 text-center py-2">
                {author.auto_selected
                  ? "搜索自动评价中..."
                  : "勾选后点击「手动评价」"}
              </p>
            )}
          </div>
        </div>

        {/* Actions */}
        <div className="flex gap-2 pt-1" onClick={(e) => e.stopPropagation()}>
          {!author.is_monitored ? (
            <Button size="sm" className="flex-1 h-7 text-[11px]" onClick={onAddMonitor} disabled={isAdding}>
              {isAdding ? <Loader2 className="h-3 w-3 mr-0.5 animate-spin" /> : <UserPlus className="h-3 w-3 mr-0.5" />}
              添加监控
            </Button>
          ) : (
            <Badge variant="outline" className="flex-1 h-7 justify-center text-[11px] border-green-500/30 text-green-400">
              已在监控
            </Badge>
          )}
          <Button
            variant="outline" size="sm" className="h-7 text-[11px] px-2"
            onClick={() => window.open(`https://www.douyin.com/user/${author.sec_uid}`, "_blank")}
          >
            <ExternalLink className="h-3 w-3" />
          </Button>
        </div>
      </div>
    </Card>
  )
}


// ── Author Detail Panel (overlay) ──

function AuthorDetailPanel({
  data, isLoading, onClose, onAddMonitor, isAdding,
}: {
  data: any; isLoading: boolean; onClose: () => void
  onAddMonitor: () => void; isAdding: boolean
}) {
  const navigate = useNavigate()
  const author = data?.author
  const history = data?.search_history || []

  const { data: monitoredAuthor } = useQuery({
    queryKey: ["author-by-secuid", author?.sec_uid],
    queryFn: async () => {
      if (!author?.is_monitored || !author?.sec_uid) return null
      const list = await authorsApi.list({ page: 1, page_size: 1, search: author.nickname })
      const match = list?.items?.find((a: any) => a.sec_uid === author.sec_uid)
      return match || null
    },
    enabled: !!author?.is_monitored && !!author?.sec_uid,
  })

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60" onClick={onClose}>
      <Card
        className="w-full max-w-2xl max-h-[85vh] overflow-y-auto m-4"
        onClick={(e) => e.stopPropagation()}
      >
        {isLoading || !author ? (
          <div className="flex items-center justify-center py-16">
            <Loader2 className="h-8 w-8 animate-spin text-primary" />
          </div>
        ) : (
          <div className="p-6 space-y-5">
            {/* Header */}
            <div className="flex items-start gap-4">
              <div className="w-16 h-16 rounded-full bg-muted overflow-hidden flex-shrink-0">
                {author.avatar_url ? (
                  <img src={author.avatar_url} className="w-full h-full object-cover" />
                ) : (
                  <div className="w-full h-full flex items-center justify-center">
                    <Users className="h-7 w-7 text-muted-foreground" />
                  </div>
                )}
              </div>
              <div className="flex-1">
                <div className="flex items-center gap-2">
                  <h2 className="text-lg font-bold">{author.nickname}</h2>
                  {author.auto_selected && (
                    <Badge className="text-xs text-emerald-400 border-emerald-500/40 bg-emerald-500/10">
                      推荐监控
                    </Badge>
                  )}
                  {author.content_type_primary && CONTENT_TYPE_MAP[author.content_type_primary] && (
                    <Badge className={cn("text-xs", CONTENT_TYPE_MAP[author.content_type_primary].color)}>
                      {CONTENT_TYPE_MAP[author.content_type_primary].text}类
                    </Badge>
                  )}
                </div>
                <p className="text-sm text-muted-foreground mt-1">
                  粉丝 {formatCount(author.follower_count)} · 出现 {author.total_appearances} 次 · 覆盖 {author.keyword_count} 个关键词
                </p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  首次发现: {author.first_seen_at ? new Date(author.first_seen_at).toLocaleDateString("zh-CN") : "-"}
                  {" · "}最近出现: {author.last_seen_at ? new Date(author.last_seen_at).toLocaleDateString("zh-CN") : "-"}
                </p>
              </div>
              <div className="text-right">
                {(author.avg_content_score || 0) > 0 ? (
                  <>
                    <p className={cn(
                      "text-3xl font-bold",
                      (author.avg_content_score || 0) >= 7 ? "text-green-400" :
                      (author.avg_content_score || 0) >= 5 ? "text-blue-400" :
                      "text-muted-foreground"
                    )}>
                      {(author.avg_content_score || 0).toFixed(1)}
                    </p>
                    <p className="text-xs text-muted-foreground">内容均分</p>
                  </>
                ) : (
                  <>
                    <p className="text-2xl font-medium text-muted-foreground/60">--</p>
                    <p className="text-xs text-muted-foreground">待评价</p>
                  </>
                )}
              </div>
            </div>

            {/* Quality Evaluation */}
            <div className="bg-muted/50 rounded-lg p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-medium flex items-center gap-1.5">
                  <Sparkles className="h-4 w-4 text-emerald-400" />
                  质量评价
                </h3>
                {(author.funnel_score || 0) > 0 && (
                  <span className="text-xs text-muted-foreground">
                    漏斗得分 {Math.round(author.funnel_score || 0).toLocaleString()}
                  </span>
                )}
              </div>

              {(author.avg_content_score || 0) > 0 ? (
                <div className="space-y-3">
                  <div className="grid grid-cols-2 gap-3">
                    <div className="rounded-lg border p-3 text-center">
                      <div className="text-[10px] text-muted-foreground mb-1">内容均分</div>
                      <div className={cn("text-2xl font-bold",
                        (author.avg_content_score || 0) >= 7 ? "text-green-400" :
                        (author.avg_content_score || 0) >= 5 ? "text-blue-400" : "text-muted-foreground"
                      )}>
                        {(author.avg_content_score || 0).toFixed(1)}
                        <span className="text-xs text-muted-foreground font-normal">/10</span>
                      </div>
                    </div>
                    <div className="rounded-lg border p-3 text-center">
                      <div className="text-[10px] text-muted-foreground mb-1">优质作品</div>
                      <div className="text-2xl font-bold text-emerald-400">
                        {author.quality_work_count || 0}
                        <span className="text-xs text-muted-foreground font-normal ml-1">
                          ({Math.round((author.quality_work_ratio || 0) * 100)}%)
                        </span>
                      </div>
                    </div>
                  </div>
                  {(author.avg_effect_metric || 0) > 0 && (
                    <div className="rounded-lg border p-3">
                      <div className="flex items-center justify-between">
                        <span className="text-xs text-muted-foreground">平均效果指标</span>
                        <span className="text-sm font-bold text-primary">
                          {(author.avg_effect_metric || 0) < 1
                            ? ((author.avg_effect_metric || 0) * 100).toFixed(1) + '%'
                            : Math.round(author.avg_effect_metric || 0).toLocaleString()}
                        </span>
                      </div>
                    </div>
                  )}
                  {author.quality_evaluated_at && (
                    <p className="text-[10px] text-muted-foreground text-right">
                      评价时间: {new Date(author.quality_evaluated_at).toLocaleString("zh-CN")}
                    </p>
                  )}
                </div>
              ) : (
                <div className="py-6 text-center text-sm text-muted-foreground">
                  <Sparkles className="h-8 w-8 mx-auto mb-2 opacity-30" />
                  <p>该作者尚未进行质量评价</p>
                  <p className="text-xs mt-1">
                    {author.auto_selected
                      ? "搜索自动评价将在下次搜索后自动执行"
                      : "返回列表勾选后点击「手动评价」"}
                  </p>
                </div>
              )}
            </div>

            {/* Activity & Industry Info */}
            {(author.activity_status || author.industry_track || author.publish_frequency_avg > 0) && (
              <div className="flex flex-wrap gap-2 text-xs">
                {author.activity_status && (
                  <Badge className={cn("text-xs",
                    author.activity_status === "active" ? "text-green-400 border-green-500/40 bg-green-500/10" :
                    author.activity_status === "slowing" ? "text-amber-400 border-amber-500/40 bg-amber-500/10" :
                    "text-red-400 border-red-500/40 bg-red-500/10"
                  )}>
                    {author.activity_status === "active" ? "活跃" : author.activity_status === "slowing" ? "放缓" : "断更"}
                    {author.publish_frequency_avg > 0 && ` · 平均${author.publish_frequency_avg.toFixed(1)}条/周`}
                  </Badge>
                )}
                {author.industry_track && (
                  <Badge variant="outline" className="text-xs text-muted-foreground">
                    赛道: {author.industry_track}
                  </Badge>
                )}
              </div>
            )}

            {/* Search History */}
            <div>
              <h3 className="text-sm font-medium mb-2">搜索出现记录 ({history.length})</h3>
              {history.length > 0 ? (
                <div className="max-h-[200px] overflow-y-auto border rounded-lg">
                  <table className="w-full text-xs">
                    <thead className="bg-muted sticky top-0">
                      <tr>
                        <th className="text-left p-2">关键词</th>
                        <th className="text-center p-2">排名</th>
                        <th className="text-right p-2">点赞</th>
                        <th className="text-right p-2">评论</th>
                        <th className="text-right p-2">时间</th>
                      </tr>
                    </thead>
                    <tbody>
                      {history.map((h: any, i: number) => (
                        <tr key={i} className="border-t">
                          <td className="p-2">
                            <Badge variant="outline" className="text-[9px]">{h.keyword}</Badge>
                          </td>
                          <td className="text-center p-2">#{h.position}</td>
                          <td className="text-right p-2">{formatCount(h.digg_count)}</td>
                          <td className="text-right p-2">{formatCount(h.comment_count)}</td>
                          <td className="text-right p-2 text-muted-foreground">
                            {h.searched_at ? new Date(h.searched_at).toLocaleDateString("zh-CN") : "-"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="border rounded-lg p-4 text-center text-xs text-muted-foreground">
                  暂无搜索记录
                </div>
              )}
            </div>

            {/* Actions */}
            <div className="flex gap-2">
              {!author.is_monitored ? (
                <Button className="flex-1" onClick={onAddMonitor} disabled={isAdding}>
                  {isAdding ? <Loader2 className="h-4 w-4 mr-1.5 animate-spin" /> : <UserPlus className="h-4 w-4 mr-1.5" />}
                  添加到监控列表
                </Button>
              ) : (
                <Button
                  variant="outline"
                  className="flex-1 border-green-500/30 text-green-400 hover:bg-green-500/10"
                  onClick={() => {
                    if (monitoredAuthor?.id) {
                      onClose()
                      navigate(`/authors/${monitoredAuthor.id}`)
                    } else {
                      toast.info("已在监控列表中，请在博主管理页面查看详情")
                    }
                  }}
                >
                  <Eye className="h-4 w-4 mr-1.5" />
                  查看详情（已监控）
                </Button>
              )}
              <Button
                variant="outline"
                onClick={() => window.open(`https://www.douyin.com/user/${author.sec_uid}`, "_blank")}
              >
                <ExternalLink className="h-4 w-4 mr-1.5" />
                抖音主页
              </Button>
              <Button variant="ghost" onClick={onClose}>关闭</Button>
            </div>
          </div>
        )}
      </Card>
    </div>
  )
}
