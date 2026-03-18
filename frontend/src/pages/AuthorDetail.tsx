import { useState, useCallback, useEffect, useRef } from "react"
import { useParams, useNavigate } from "react-router-dom"
import { useGoBack } from "@/hooks/useGoBack"
import { useQuery, useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Switch } from "@/components/ui/switch"
import { Input } from "@/components/ui/input"
import {
  ArrowLeft, Users, Video, TrendingUp, TrendingDown, Flame, RefreshCw, Brain, Loader2,
  BarChart3, Clock, Heart, ArrowUpDown, Search, Filter, Trash2, Check, X, History, GitCompare, Sparkles, FolderPlus,
} from "lucide-react"
import { AuthorViralConfigDialog } from "@/components/authors/AuthorViralConfigDialog"
import { GroupManagementDialog } from "@/components/authors/GroupManagementDialog"
import { ContentCreationDialog } from "@/components/authors/ContentCreationDialog"
import { authorsApi, videosApi, analysisApi } from "@/lib/api"
import { formatCount, parseUTC } from "@/lib/utils"
import { toast } from "sonner"
import { VideoCard } from "@/components/videos/VideoCard"
import { useInfiniteScroll } from "@/hooks/useInfiniteScroll"
import {
  ResponsiveContainer, RadarChart, PolarGrid, PolarAngleAxis,
  PolarRadiusAxis, Radar, LineChart, Line, XAxis, YAxis, Tooltip,
  CartesianGrid, BarChart, Bar, Cell,
} from "recharts"

export default function AuthorDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const goBack = useGoBack("/resources")
  const queryClient = useQueryClient()
  const authorId = Number(id)
  const [aiAnalysis, setAiAnalysis] = useState<string | null>(null)
  const [videoSortBy, setVideoSortBy] = useState("publish_time")
  const [videoSortOrder, setVideoSortOrder] = useState("desc")
  const [videoSearch, setVideoSearch] = useState("")
  const [searchInput, setSearchInput] = useState("")
  const [editingInterval, setEditingInterval] = useState(false)
  const [intervalValue, setIntervalValue] = useState(0)
  const intervalRef = useRef<HTMLInputElement>(null)

  const { data: author, isLoading: authorLoading } = useQuery({
    queryKey: ["author", authorId],
    queryFn: () => authorsApi.get(authorId),
    enabled: !!authorId,
  })

  const { data: stats, isLoading: statsLoading } = useQuery({
    queryKey: ["author-stats", authorId],
    queryFn: () => fetch(`/api/authors/${authorId}/stats`).then(r => r.json()),
    enabled: !!authorId,
  })

  const { data: searchAppearances } = useQuery({
    queryKey: ["author-search-appearances", author?.sec_uid],
    queryFn: () => authorsApi.getSearchAppearances(author!.sec_uid),
    enabled: !!author?.sec_uid,
  })

  // Author's videos with infinite scroll
  const {
    data: videosData,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: ["videos", { author_id: authorId, sort_by: videoSortBy, sort_order: videoSortOrder, search: videoSearch }],
    queryFn: ({ pageParam = 1 }) =>
      videosApi.list({
        page: pageParam,
        page_size: 20,
        author_id: authorId,
        sort_by: videoSortBy,
        sort_order: videoSortOrder,
        ...(videoSearch ? { search: videoSearch } : {}),
      }),
    getNextPageParam: (lastPage: any) =>
      lastPage.page < lastPage.total_pages ? lastPage.page + 1 : undefined,
    initialPageParam: 1,
    enabled: !!authorId,
  })

  const videos = videosData?.pages.flatMap((p: any) => p.items) || []
  const totalVideos = videosData?.pages[0]?.total || 0

  const loadMore = useCallback(() => {
    if (hasNextPage && !isFetchingNextPage) fetchNextPage()
  }, [hasNextPage, isFetchingNextPage, fetchNextPage])

  const sentinelRef = useInfiniteScroll(loadMore, hasNextPage === true && !isFetchingNextPage)

  const handleSearchSubmit = useCallback(() => {
    setVideoSearch(searchInput.trim())
  }, [searchInput])

  const toggleMonitoring = useMutation({
    mutationFn: () => authorsApi.update(authorId, { is_monitoring: !author?.is_monitoring }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["author", authorId] })
      toast.success(author?.is_monitoring ? "已停止监控" : "已开始监控")
    },
  })

  const updateInterval = useMutation({
    mutationFn: (minutes: number) => authorsApi.update(authorId, { check_interval_minutes: minutes }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["author", authorId] })
      toast.success(intervalValue > 0 ? "已设置自定义间隔" : "已恢复自适应")
      setEditingInterval(false)
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const remove = useMutation({
    mutationFn: () => authorsApi.delete(authorId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["authors"] })
      toast.success("已删除博主")
      navigate("/resources")
    },
  })

  useEffect(() => {
    if (author) setIntervalValue(author.check_interval_minutes || 0)
  }, [author])

  useEffect(() => {
    if (editingInterval && intervalRef.current) {
      intervalRef.current.focus()
      intervalRef.current.select()
    }
  }, [editingInterval])

  const refreshMut = useMutation({
    mutationFn: () => authorsApi.refresh(authorId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["author", authorId] })
      queryClient.invalidateQueries({ queryKey: ["author-stats", authorId] })
      toast.success("博主数据已刷新")
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const autoRefreshed = useRef(false)
  useEffect(() => {
    if (
      author &&
      !autoRefreshed.current &&
      !refreshMut.isPending &&
      author.follower_count === 0 &&
      author.following_count === 0 &&
      author.total_favorited === 0
    ) {
      autoRefreshed.current = true
      refreshMut.mutate()
    }
  }, [author])

  const [analyzing, setAnalyzing] = useState(false)
  const handleAnalyzeStrategy = async () => {
    setAnalyzing(true)
    try {
      const result = await analysisApi.analyzeAuthorStrategy(authorId)
      setAiAnalysis(result.data?.analysis || "分析完成，但无结果返回")
      toast.success("策略分析完成")
    } catch (err: any) {
      toast.error(err.message || "分析失败")
    } finally {
      setAnalyzing(false)
    }
  }

  if (authorLoading || statsLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    )
  }

  if (!author) {
    return (
      <div className="flex flex-col items-center py-20 text-muted-foreground">
        <p>博主不存在</p>
        <Button variant="outline" className="mt-4" onClick={goBack}>
          返回上一页
        </Button>
      </div>
    )
  }

  // Quality data for radar chart
  const quality = stats?.quality || { score: 0, detail: {} }
  const detail = quality.detail || {}
  const radarData = [
    { dimension: "爆款率", value: detail.viral_rate?.score || 0, max: 25 },
    { dimension: "稳定性", value: detail.stability?.score || 0, max: 20 },
    { dimension: "更新频率", value: detail.frequency?.score || 0, max: 20 },
    { dimension: "互动质量", value: detail.engagement?.score || 0, max: 20 },
    { dimension: "成长趋势", value: detail.growth?.score || 0, max: 15 },
  ].map(d => ({ ...d, normalized: d.max > 0 ? (d.value / d.max) * 100 : 0 }))

  const hourColors = (count: number, max: number) => {
    if (max === 0) return "#334155"
    const intensity = count / max
    if (intensity > 0.7) return "#3b82f6"
    if (intensity > 0.4) return "#60a5fa"
    if (intensity > 0) return "#93c5fd"
    return "#334155"
  }

  const maxHourCount = Math.max(...(stats?.publish_time_distribution?.map((d: any) => d.count) || [0]))
  const isCustomInterval = author?.check_interval_minutes && author.check_interval_minutes > 0 && author.check_interval_minutes !== 60

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="icon" onClick={goBack}>
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <h1 className="text-xl font-bold">博主详情</h1>
        </div>

        {/* Action Buttons */}
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg border bg-card">
            <span className="text-xs text-muted-foreground">监控</span>
            <Switch
              checked={author?.is_monitoring}
              onCheckedChange={() => toggleMonitoring.mutate()}
            />
          </div>

          {editingInterval ? (
            <div className="flex items-center gap-1 px-2 py-1 rounded-lg border bg-card">
              <Clock className="h-3 w-3 text-muted-foreground" />
              <Input
                ref={intervalRef}
                type="number"
                className="w-16 h-6 text-xs text-center px-1"
                value={intervalValue}
                min={0}
                max={1440}
                placeholder="0=自适应"
                onChange={(e) => setIntervalValue(Number(e.target.value))}
                onKeyDown={(e) => {
                  if (e.key === "Enter") updateInterval.mutate(intervalValue)
                  if (e.key === "Escape") setEditingInterval(false)
                }}
              />
              <span className="text-xs text-muted-foreground">分钟</span>
              <Button variant="ghost" size="icon" className="h-6 w-6" onClick={() => updateInterval.mutate(intervalValue)}>
                <Check className="h-3 w-3 text-green-500" />
              </Button>
              <Button variant="ghost" size="icon" className="h-6 w-6" onClick={() => setEditingInterval(false)}>
                <X className="h-3 w-3 text-muted-foreground" />
              </Button>
            </div>
          ) : (
            <Button
              variant="outline"
              size="sm"
              className="h-8 text-xs"
              onClick={() => setEditingInterval(true)}
            >
              <Clock className="h-3 w-3 mr-1" />
              {isCustomInterval ? `每 ${author.check_interval_minutes} 分钟` : "自适应"}
            </Button>
          )}

          <AuthorViralConfigDialog authorId={authorId} authorName={author?.nickname || "Unknown"} />

          <Button
            variant="outline"
            size="sm"
            className="h-8 text-xs"
            onClick={() => navigate(`/discovery/authors?sec_uid=${author?.sec_uid}`)}
          >
            <History className="h-3 w-3 mr-1" />
            搜索记录
          </Button>

          <Button
            variant="outline"
            size="sm"
            className="h-8 text-xs text-destructive hover:text-destructive"
            onClick={() => {
              if (confirm(`确认删除博主 "${author?.nickname}"？`)) remove.mutate()
            }}
          >
            <Trash2 className="h-3 w-3 mr-1" />
            删除
          </Button>
        </div>
      </div>

      {/* Profile Card */}
      <Card>
        <CardContent className="p-6">
          <div className="flex items-start gap-6">
            {/* Avatar + Info */}
            <div className="flex items-start gap-4 flex-1">
              <div className="w-16 h-16 rounded-full bg-muted overflow-hidden flex-shrink-0">
                {author.avatar_url ? (
                  <img src={author.avatar_url} alt={author.nickname} className="w-full h-full object-cover" />
                ) : (
                  <div className="w-full h-full flex items-center justify-center">
                    <Users className="h-6 w-6 text-muted-foreground" />
                  </div>
                )}
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <h2 className="text-lg font-bold">{author.nickname}</h2>
                  {author.groups?.map((g: string) => (
                    <Badge key={g} variant="outline">{g}</Badge>
                  ))}
                </div>
                <p className="text-sm text-muted-foreground mt-0.5">
                  {author.unique_id ? `@${author.unique_id}` : author.sec_uid?.slice(0, 20)}
                </p>
                {author.ip_location && (
                  <p className="text-xs text-muted-foreground mt-1">📍 {author.ip_location}</p>
                )}
                <p className="text-sm text-muted-foreground mt-1 line-clamp-2">{author.signature || "暂无简介"}</p>

                {/* Stats Grid */}
                <div className="grid grid-cols-4 gap-3 mt-3">
                  <div className="text-center">
                    <p className="text-sm font-medium">{formatCount(author.follower_count)}</p>
                    <p className="text-[10px] text-muted-foreground">粉丝</p>
                  </div>
                  <div className="text-center">
                    <div className="flex items-center justify-center gap-1">
                      <p className="text-sm font-medium">{author.yesterday_growth || 0}</p>
                      {author.growth_trend > 0 && <TrendingUp className="h-3 w-3 text-green-500" />}
                      {author.growth_trend < 0 && <TrendingDown className="h-3 w-3 text-red-500" />}
                    </div>
                    <p className="text-[10px] text-muted-foreground">昨日增粉</p>
                  </div>
                  <div className="text-center">
                    <p className="text-sm font-medium">
                      {author.follower_count > 0 ? (author.total_favorited / author.follower_count).toFixed(1) : "0"}
                    </p>
                    <p className="text-[10px] text-muted-foreground">赞粉比</p>
                  </div>
                  <div className="text-center">
                    <p className="text-sm font-medium">{author.aweme_count}</p>
                    <p className="text-[10px] text-muted-foreground">作品数</p>
                  </div>
                </div>

                {/* Intention Stats */}
                <div className="grid grid-cols-2 gap-3 mt-2">
                  <div className="text-center">
                    <p className="text-sm font-medium text-primary">{author.avg_intention_count?.toFixed(1) || 0}</p>
                    <p className="text-[10px] text-muted-foreground">平均意向数</p>
                  </div>
                  <div className="text-center">
                    <p className="text-sm font-medium text-orange-500">{author.intention_work_rate?.toFixed(1) || 0}%</p>
                    <p className="text-[10px] text-muted-foreground">意向作品率</p>
                  </div>
                </div>

                {/* Action Buttons */}
                <div className="flex gap-2 mt-3">
                  <Button size="sm" variant="outline" className="flex-1 h-8 text-xs" onClick={() => navigate(`/authors/compare?ids=${authorId}`)}>
                    <GitCompare className="h-3 w-3 mr-1" />
                    PK对比
                  </Button>
                  <ContentCreationDialog
                    authorId={authorId}
                    authorName={author?.nickname || "Unknown"}
                    trigger={
                      <Button size="sm" variant="outline" className="flex-1 h-8 text-xs">
                        <Sparkles className="h-3 w-3 mr-1" />
                        创作
                      </Button>
                    }
                  />
                  <GroupManagementDialog
                    authorId={authorId}
                    authorName={author?.nickname || "Unknown"}
                    trigger={
                      <Button size="sm" variant="outline" className="flex-1 h-8 text-xs">
                        <FolderPlus className="h-3 w-3 mr-1" />
                        分组
                      </Button>
                    }
                  />
                </div>
              </div>
            </div>

            {/* Quality Score Radar */}
            <div className="w-64 flex flex-col items-center">
              <div className="text-center mb-2">
                <span className="text-3xl font-bold text-primary">{quality.score?.toFixed(0) || 0}</span>
                <span className="text-sm text-muted-foreground ml-1">/ 100</span>
              </div>
              <div className="w-full h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <RadarChart data={radarData}>
                    <PolarGrid stroke="#475569" />
                    <PolarAngleAxis
                      dataKey="dimension"
                      tick={{ fill: "#94a3b8", fontSize: 11 }}
                    />
                    <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                    <Radar
                      dataKey="normalized"
                      stroke="#22d3ee"
                      fill="#22d3ee"
                      fillOpacity={0.25}
                    />
                  </RadarChart>
                </ResponsiveContainer>
              </div>
              <Button
                variant="outline"
                size="sm"
                className="mt-1"
                onClick={() => refreshMut.mutate()}
                disabled={refreshMut.isPending}
              >
                <RefreshCw className={`h-3 w-3 mr-1 ${refreshMut.isPending ? "animate-spin" : ""}`} />
                刷新数据
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Stats Cards */}
      <div className="grid grid-cols-5 gap-4">
        {[
          { label: "总视频", value: stats?.total_videos || 0, icon: Video, color: "text-blue-400" },
          { label: "爆款率", value: `${stats?.viral_rate || 0}%`, icon: Flame, color: "text-orange-400" },
          { label: "周发布频率", value: `${stats?.avg_frequency || 0}篇/周`, icon: Clock, color: "text-green-400" },
          { label: "平均互动率", value: `${stats?.avg_engagement_rate || 0}%`, icon: Heart, color: "text-rose-400" },
          {
            label: "起号时间",
            value: author?.created_at ? new Date(author.created_at).toLocaleDateString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' }).replace(/\//g, '-') : '-',
            icon: Users,
            color: "text-cyan-400"
          },
        ].map(({ label, value, icon: Icon, color }) => (
          <Card key={label} className="p-4">
            <div className="flex items-center gap-2 mb-1">
              <Icon className={`h-4 w-4 ${color}`} />
              <span className="text-xs text-muted-foreground">{label}</span>
            </div>
            <p className="text-xl font-bold">{value}</p>
          </Card>
        ))}
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-2 gap-4">
        {/* Top 10 Viral Videos */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <Flame className="h-4 w-4 text-orange-400" />
              爆款作品 TOP 10
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {stats?.top10?.map((v: any, i: number) => (
                <div
                  key={v.id}
                  className="flex items-center gap-2 py-1.5 px-2 rounded hover:bg-muted/50 cursor-pointer transition-colors"
                  onClick={() => navigate(`/videos/${v.id}`)}
                >
                  <span className={`text-xs font-bold w-5 text-center ${i < 3 ? "text-orange-400" : "text-muted-foreground"}`}>
                    {i + 1}
                  </span>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm truncate">{v.desc || "无标题"}</p>
                    <div className="flex gap-3 text-[10px] text-muted-foreground mt-0.5">
                      <span>{formatCount(v.digg_count)} 赞</span>
                      <span>{formatCount(v.comment_count)} 评</span>
                      <span>{formatCount(v.collect_count)} 藏</span>
                    </div>
                  </div>
                  <Badge
                    variant="outline"
                    className={`text-[10px] ${
                      v.viral_level === "super_viral" ? "border-rose-500 text-rose-400" :
                      v.viral_level === "viral" ? "border-orange-500 text-orange-400" :
                      "border-muted"
                    }`}
                  >
                    {v.viral_score?.toFixed(0)}分
                  </Badge>
                </div>
              ))}
              {(!stats?.top10 || stats.top10.length === 0) && (
                <p className="text-sm text-muted-foreground text-center py-4">暂无数据</p>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Score Trend */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-green-400" />
              作品表现趋势（近30条）
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={stats?.score_trend || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                  <XAxis
                    dataKey="date"
                    tick={{ fill: "#94a3b8", fontSize: 10 }}
                    tickFormatter={(v) => {
                      if (!v) return ""
                      const d = parseUTC(v)
                      return `${d.getMonth() + 1}/${d.getDate()}`
                    }}
                  />
                  <YAxis
                    domain={[0, 100]}
                    tick={{ fill: "#94a3b8", fontSize: 10 }}
                  />
                  <Tooltip
                    contentStyle={{ background: "#1e293b", border: "1px solid #475569", borderRadius: "8px", fontSize: "12px", color: "#e2e8f0" }}
                    labelStyle={{ color: "#94a3b8" }}
                    labelFormatter={(v) => {
                      if (!v) return ""
                      const d = parseUTC(v)
                      return d.toLocaleDateString()
                    }}
                    formatter={(value: any) => [`${value?.toFixed(0)}分`, "爆款分"]}
                  />
                  <Line
                    type="monotone"
                    dataKey="score"
                    stroke="#10b981"
                    strokeWidth={2}
                    dot={{ r: 3, fill: "#10b981" }}
                    activeDot={{ r: 5, fill: "#34d399", stroke: "#10b981", strokeWidth: 2 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Search Appearances */}
      {searchAppearances?.search_history && searchAppearances.search_history.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <Search className="h-4 w-4 text-cyan-400" />
              搜索出现记录
              <Badge variant="secondary" className="ml-2 text-xs">
                {searchAppearances.total_appearances || 0} 次
              </Badge>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-2 gap-3">
              {searchAppearances.search_history.map((item: any) => (
                <div
                  key={item.keyword_id}
                  className="flex items-center justify-between p-3 rounded-lg border hover:border-primary/30 transition-colors"
                >
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium truncate">{item.keyword}</p>
                    <p className="text-xs text-muted-foreground mt-1">
                      最后出现: {item.last_seen ? new Date(item.last_seen).toLocaleDateString() : '-'}
                    </p>
                  </div>
                  <Badge variant="outline" className="ml-2">
                    {item.appearance_count} 次
                  </Badge>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Second Row: Publish Distribution + Hashtags */}
      <div className="grid grid-cols-2 gap-4">
        {/* Publish Time Distribution */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <Clock className="h-4 w-4 text-blue-400" />
              发布时间分布
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stats?.publish_time_distribution || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                  <XAxis
                    dataKey="hour"
                    tick={{ fill: "#94a3b8", fontSize: 10 }}
                    tickFormatter={(v) => `${v}时`}
                  />
                  <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} />
                  <Tooltip
                    contentStyle={{ background: "#1e293b", border: "1px solid #475569", borderRadius: "8px", fontSize: "12px", color: "#e2e8f0" }}
                    labelStyle={{ color: "#94a3b8" }}
                    formatter={(value: any) => [`${value} 条`, "发布数"]}
                    labelFormatter={(v) => `${v}:00 - ${v}:59`}
                  />
                  <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                    {(stats?.publish_time_distribution || []).map((entry: any, index: number) => (
                      <Cell key={index} fill={hourColors(entry.count, maxHourCount)} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        {/* Hashtag Cloud */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-purple-400" />
              话题标签词云
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex flex-wrap gap-2 max-h-52 overflow-y-auto">
              {stats?.hashtag_stats?.map((ht: any) => {
                const maxCount = stats.hashtag_stats[0]?.count || 1
                const sizeClass = ht.count / maxCount > 0.6 ? "text-sm font-medium" :
                  ht.count / maxCount > 0.3 ? "text-xs" : "text-[10px]"
                return (
                  <Badge
                    key={ht.tag}
                    variant="outline"
                    className={`${sizeClass} cursor-default`}
                  >
                    #{ht.tag}
                    <span className="ml-1 text-muted-foreground">{ht.count}</span>
                  </Badge>
                )
              })}
              {(!stats?.hashtag_stats || stats.hashtag_stats.length === 0) && (
                <p className="text-sm text-muted-foreground">暂无标签数据</p>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* AI Strategy Analysis */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm flex items-center gap-2">
            <Brain className="h-4 w-4 text-violet-400" />
            AI 策略分析
          </CardTitle>
        </CardHeader>
        <CardContent>
          {aiAnalysis ? (
            <div className="prose prose-sm prose-invert max-w-none">
              <div className="whitespace-pre-wrap text-sm leading-relaxed">{aiAnalysis}</div>
            </div>
          ) : (
            <div className="text-center py-6">
              <p className="text-sm text-muted-foreground mb-3">
                使用 AI 分析该博主的内容策略、选题规律和爆款密码
              </p>
              <Button
                onClick={handleAnalyzeStrategy}
                disabled={analyzing}
              >
                {analyzing ? (
                  <>
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                    分析中...
                  </>
                ) : (
                  <>
                    <Brain className="h-4 w-4 mr-2" />
                    开始 AI 策略分析
                  </>
                )}
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      {/* All Videos */}
      <div>
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold flex items-center gap-2">
            <Video className="h-4 w-4" />
            该博主的所有视频
            <span className="text-sm font-normal text-muted-foreground ml-1">
              ({videos.length}/{totalVideos})
            </span>
          </h2>
        </div>

        {/* Filter & Sort Toolbar */}
        <div className="flex items-center gap-3 mb-4 flex-wrap">
          {/* Search */}
          <div className="flex items-center gap-1.5 flex-1 min-w-[200px] max-w-[360px]">
            <div className="relative flex-1">
              <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
              <input
                type="text"
                placeholder="搜索视频标题..."
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleSearchSubmit()}
                className="w-full pl-8 pr-3 py-1.5 text-sm rounded-md border border-border bg-background text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>
            {videoSearch && (
              <Button
                variant="ghost"
                size="sm"
                className="h-8 px-2 text-xs"
                onClick={() => { setSearchInput(""); setVideoSearch("") }}
              >
                清除
              </Button>
            )}
          </div>

          {/* Sort Options */}
          <div className="flex items-center gap-1.5">
            <Filter className="h-3.5 w-3.5 text-muted-foreground" />
            <span className="text-xs text-muted-foreground">排序:</span>
            {[
              { key: "publish_time", label: "发布时间" },
              { key: "digg_count", label: "点赞数" },
              { key: "comment_count", label: "评论数" },
              { key: "share_count", label: "分享数" },
              { key: "collect_count", label: "收藏数" },
            ].map(({ key, label }) => (
              <Button
                key={key}
                variant={videoSortBy === key ? "default" : "outline"}
                size="sm"
                className="h-7 px-2.5 text-xs"
                onClick={() => {
                  if (videoSortBy === key) {
                    setVideoSortOrder(prev => prev === "desc" ? "asc" : "desc")
                  } else {
                    setVideoSortBy(key)
                    setVideoSortOrder("desc")
                  }
                }}
              >
                {label}
                {videoSortBy === key && (
                  <ArrowUpDown className={`ml-1 h-3 w-3 ${videoSortOrder === "asc" ? "rotate-180" : ""} transition-transform`} />
                )}
              </Button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {videos.map((video: any) => (
            <VideoCard key={video.id} video={video} />
          ))}
        </div>

        {videos.length === 0 && !isFetchingNextPage && (
          <div className="text-center py-12 text-muted-foreground text-sm">
            {videoSearch ? "未找到匹配的视频" : "暂无视频数据"}
          </div>
        )}

        {/* Infinite scroll sentinel — auto-loads, no user action needed */}
        <div ref={sentinelRef} className="flex items-center justify-center py-4">
          {isFetchingNextPage && (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              加载中...
            </div>
          )}
          {!hasNextPage && videos.length > 0 && (
            <span className="text-xs text-muted-foreground/60">- 已加载全部 {totalVideos} 个视频 -</span>
          )}
        </div>
      </div>
    </div>
  )
}
