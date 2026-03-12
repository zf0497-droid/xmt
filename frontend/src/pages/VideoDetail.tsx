import { useState, useMemo, useCallback, useRef } from "react"
import { useParams, useNavigate } from "react-router-dom"
import { useGoBack } from "@/hooks/useGoBack"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  ArrowLeft, Heart, MessageCircle, Share2, Play, Download, FileText, Copy, Check, Bookmark,
  AlertTriangle, TrendingUp, BarChart3, BookmarkPlus, RefreshCw, Loader2, ExternalLink, RotateCw,
  VideoOff, UserPlus, UserMinus, CheckCircle2,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { videosApi, libraryApi, authorsApi } from "@/lib/api"
import CommentDrawer from "@/components/videos/CommentDrawer"
import { cn, formatCount, formatDate, parseUTC } from "@/lib/utils"
import { toast } from "sonner"
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend, ReferenceDot } from "recharts"

export default function VideoDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const goBack = useGoBack("/resources")
  const queryClient = useQueryClient()
  const [copied, setCopied] = useState(false)
  const [commentDrawerOpen, setCommentDrawerOpen] = useState(false)

  const [videoKey, setVideoKey] = useState(0)
  const [refreshingVideo, setRefreshingVideo] = useState(false)
  const [videoFailed, setVideoFailed] = useState(false)
  const errorRetryCount = useRef(0)

  const { data: video, isLoading, dataUpdatedAt } = useQuery({
    queryKey: ["video", id],
    queryFn: () => videosApi.get(Number(id)),
    enabled: !!id,
    refetchInterval: 60_000,
  })

  const { data: metricsData } = useQuery({
    queryKey: ["video-metrics", id],
    queryFn: () => videosApi.metrics(Number(id)),
    enabled: !!id,
    refetchInterval: 60_000,
  })

  const refreshMutation = useMutation({
    mutationFn: () => videosApi.refresh(Number(id)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["video", id] })
      queryClient.invalidateQueries({ queryKey: ["video-metrics", id] })
      toast.success("数据已刷新")
    },
    onError: (err: Error) => toast.error("刷新失败: " + err.message),
  })

  const toggleMonitorMutation = useMutation({
    mutationFn: () => {
      if (!video?.author_id) return Promise.reject(new Error("无作者信息"))
      return authorsApi.update(video.author_id, { is_monitoring: !video.author_is_monitoring })
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["video", id] })
      queryClient.invalidateQueries({ queryKey: ["authors"] })
      toast.success(video?.author_is_monitoring ? "已取消监控" : "已加入监控")
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const extractMutation = useMutation({
    mutationFn: () => videosApi.extractTranscript(Number(id)),
    onSuccess: (data: any) => {
      const source = data?.data?.source
      if (source === "processing") {
        toast.info(data?.data?.message || "正在通过AI语音识别提取中，请稍后刷新...")
        const pollInterval = setInterval(async () => {
          const video = await videosApi.get(Number(id))
          if (video?.transcript && video?.transcript_source !== "processing") {
            clearInterval(pollInterval)
            queryClient.invalidateQueries({ queryKey: ["video", id] })
            const srcLabel: Record<string, string> = {
              subtitle: "从抖音字幕提取成功",
              asr: "通过云端AI语音识别提取成功",
              whisper: "通过AI语音识别提取成功",
              desc: "未找到语音文案，暂用视频描述",
            }
            toast.success(srcLabel[video.transcript_source] || "文案提取完成")
          }
        }, 5000)
        setTimeout(() => clearInterval(pollInterval), 120000)
      } else {
        queryClient.invalidateQueries({ queryKey: ["video", id] })
        const sourceLabel: Record<string, string> = {
          subtitle: "从抖音字幕提取成功",
          asr: "通过云端AI语音识别提取成功",
          whisper: "通过AI语音识别提取成功",
          desc: "未找到语音文案，暂用视频描述",
          none: "未能提取到文案",
        }
        toast.success(sourceLabel[source] || "文案提取完成")
      }
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const handleDownload = () => {
    const a = document.createElement("a")
    a.href = videosApi.saveUrl(Number(id))
    a.download = ""
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    toast.success("开始下载...")
  }

  const handleManualRefreshVideo = async () => {
    setRefreshingVideo(true)
    setVideoFailed(false)
    errorRetryCount.current = 0
    try {
      await videosApi.refresh(Number(id))
      queryClient.invalidateQueries({ queryKey: ["video", id] })
      setVideoKey((k) => k + 1)
      toast.success("视频源已刷新")
    } catch {
      setVideoFailed(true)
      toast.error("视频源刷新失败，可稍后重试")
    } finally {
      setRefreshingVideo(false)
    }
  }

  const handleVideoError = () => {
    if (errorRetryCount.current >= 1) {
      setVideoFailed(true)
      return
    }
    errorRetryCount.current += 1
    setRefreshingVideo(true)
    videosApi.refresh(Number(id)).then(() => {
      queryClient.invalidateQueries({ queryKey: ["video", id] })
      setVideoKey((k) => k + 1)
    }).catch(() => {
      setVideoFailed(true)
    }).finally(() => {
      setRefreshingVideo(false)
    })
  }

  const handleVideoCanPlay = () => {
    errorRetryCount.current = 0
    setVideoFailed(false)
  }

  const douyinUrl = video?.aweme_id
    ? `https://www.douyin.com/video/${video.aweme_id}`
    : null

  const metrics = metricsData?.items || []

  const isMultiDay = useMemo(() => {
    if (metrics.length < 2) return false
    const first = parseUTC(metrics[0].recorded_at)
    const last = parseUTC(metrics[metrics.length - 1].recorded_at)
    return first.toDateString() !== last.toDateString()
  }, [metrics])

  const formatXAxis = useCallback((v: string) => {
    const d = parseUTC(v)
    if (isMultiDay) {
      return `${(d.getMonth() + 1).toString().padStart(2, "0")}/${d.getDate().toString().padStart(2, "0")} ${d.getHours().toString().padStart(2, "0")}:${d.getMinutes().toString().padStart(2, "0")}`
    }
    return d.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })
  }, [isMultiDay])

  const copyTranscript = async () => {
    if (!video?.transcript) return
    try {
      await navigator.clipboard.writeText(video.transcript)
      setCopied(true)
      toast.success("文案已复制到剪贴板")
      setTimeout(() => setCopied(false), 2000)
    } catch {
      toast.error("复制失败")
    }
  }

  if (isLoading) {
    return <div className="flex items-center justify-center py-20 text-muted-foreground">加载中...</div>
  }
  if (!video) {
    return <div className="flex items-center justify-center py-20 text-muted-foreground">视频不存在</div>
  }

  const lastMetric = metrics.length > 0 ? metrics[metrics.length - 1] : null

  const bestScore = Math.max(video.marketing_fast_score || 0, video.ip_fast_score || 0, video.traffic_fast_score || 0)

  return (
    <div className="h-[calc(100vh-7.5rem)] flex flex-col">
      {/* Top bar */}
      <div className="flex items-center justify-between shrink-0 mb-2">
        <Button variant="ghost" size="sm" className="h-7 text-xs gap-1" onClick={goBack}>
          <ArrowLeft className="h-3.5 w-3.5" /> 返回
        </Button>
        <div className="flex items-center gap-2">
          {dataUpdatedAt > 0 && (
            <span className="text-[10px] text-muted-foreground">
              {new Date(dataUpdatedAt).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })} 更新
            </span>
          )}
          <Button variant="ghost" size="icon" className="h-7 w-7" onClick={() => refreshMutation.mutate()} disabled={refreshMutation.isPending}>
            <RefreshCw className={cn("h-3.5 w-3.5", refreshMutation.isPending && "animate-spin")} />
          </Button>
          {douyinUrl && (
            <Button variant="ghost" size="sm" className="h-7 text-xs gap-1 text-muted-foreground" onClick={() => window.open(douyinUrl, "_blank")}>
              <ExternalLink className="h-3 w-3" /> 抖音
            </Button>
          )}
        </div>
      </div>

      {/* Main: Video (left) + Info (right) */}
      <div className="flex-1 min-h-0 flex gap-4">
        {/* ── LEFT: Vertical video player ── */}
        <div className="shrink-0 w-[320px] flex flex-col">
          <div className="relative group flex-1 rounded-xl overflow-hidden bg-black border border-border/30">
            {videoFailed ? (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 text-muted-foreground">
                <VideoOff className="h-10 w-10 opacity-40" />
                <p className="text-sm">视频源暂时不可用</p>
                <Button variant="outline" size="sm" className="text-xs gap-1.5" onClick={handleManualRefreshVideo} disabled={refreshingVideo}>
                  {refreshingVideo ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RotateCw className="h-3.5 w-3.5" />}
                  刷新源地址
                </Button>
                {douyinUrl && (
                  <Button variant="ghost" size="sm" className="text-xs gap-1 text-muted-foreground" onClick={() => window.open(douyinUrl, "_blank")}>
                    <ExternalLink className="h-3 w-3" /> 在抖音观看
                  </Button>
                )}
              </div>
            ) : (
              <video
                key={videoKey}
                src={`${videosApi.streamUrl(Number(id))}?t=${videoKey}`}
                controls
                className="absolute inset-0 w-full h-full object-contain"
                poster={video.cover_url}
                onError={handleVideoError}
                onCanPlay={handleVideoCanPlay}
              />
            )}
            {!videoFailed && (
              <Button
                variant="secondary"
                size="icon"
                className="absolute top-2 right-2 h-7 w-7 opacity-0 group-hover:opacity-80 transition-opacity bg-black/60 hover:bg-black/80 border-0"
                onClick={handleManualRefreshVideo}
                disabled={refreshingVideo}
              >
                <RotateCw className={cn("h-3.5 w-3.5 text-white", refreshingVideo && "animate-spin")} />
              </Button>
            )}
            {refreshingVideo && !videoFailed && (
              <div className="absolute inset-0 flex items-center justify-center bg-black/60">
                <Loader2 className="h-5 w-5 animate-spin text-white" />
              </div>
            )}
          </div>
        </div>

        {/* ── RIGHT: All info ── */}
        <div className="flex-1 min-w-0 flex flex-col gap-2.5 pr-1">
          {/* Author row + 监控 + score */}
          <div className="flex items-start gap-3 shrink-0">
            <div
              className="flex items-center gap-2.5 flex-1 min-w-0 cursor-pointer hover:bg-accent/30 rounded-lg px-2 py-2 -mx-2 transition-colors"
              onClick={() => video.author_id && navigate(`/authors/${video.author_id}`)}
            >
              {video.author_avatar ? (
                <img src={video.author_avatar} alt="" className="w-10 h-10 rounded-full ring-2 ring-primary/20 shrink-0" />
              ) : (
                <div className="w-10 h-10 rounded-full bg-muted flex items-center justify-center shrink-0">
                  <Play className="h-4 w-4 text-muted-foreground" />
                </div>
              )}
              <div className="flex-1 min-w-0">
                <p className="text-sm font-semibold truncate">@{video.author_nickname}</p>
                <p className="text-[11px] text-muted-foreground">{formatDate(video.publish_time)}</p>
              </div>
            </div>
            {/* 监控：已监控可点取消，未监控可点添加 */}
            {video.author_id && (
              <div className="shrink-0" onClick={(e) => e.stopPropagation()}>
                {video.author_is_monitoring ? (
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-8 text-xs gap-1.5 border-green-500/40 text-green-400 hover:bg-destructive/10 hover:border-destructive/40 hover:text-destructive"
                    onClick={() => toggleMonitorMutation.mutate()}
                    disabled={toggleMonitorMutation.isPending}
                  >
                    {toggleMonitorMutation.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                    已监控
                  </Button>
                ) : (
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-8 text-xs gap-1.5"
                    onClick={() => toggleMonitorMutation.mutate()}
                    disabled={toggleMonitorMutation.isPending}
                  >
                    {toggleMonitorMutation.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <UserPlus className="h-3.5 w-3.5" />}
                    监控
                  </Button>
                )}
              </div>
            )}
            {bestScore > 0 && (
              <div className="shrink-0 flex flex-col items-center px-3 py-1.5 rounded-lg bg-accent/30">
                <span className={cn("text-2xl font-bold leading-none tabular-nums",
                  bestScore >= 70 ? "text-green-400" : bestScore >= 40 ? "text-blue-400" : "text-muted-foreground"
                )}>{Math.round(bestScore)}</span>
                <span className="text-[9px] text-muted-foreground mt-0.5">最高维度</span>
              </div>
            )}
          </div>

          {/* Description + Badges */}
          <div className="shrink-0">
            <p className="text-[13px] leading-relaxed text-foreground/90 line-clamp-3">{video.desc || "无描述"}</p>
            <div className="flex items-center gap-1.5 flex-wrap mt-2">
              {(() => {
                let dims: string[] = []
                try { dims = JSON.parse(video.qualified_dimensions || "[]") } catch {}
                if (dims.length === 0 && video.content_type_label) dims = [video.content_type_label]
                return dims.map((d: string) => (
                  <Badge key={d} variant="outline" className={cn("text-[10px] h-5 px-2",
                    d === "marketing" ? "bg-orange-500/10 text-orange-400 border-orange-500/20" :
                    d === "ip_building" ? "bg-violet-500/10 text-violet-400 border-violet-500/20" :
                    "bg-cyan-500/10 text-cyan-400 border-cyan-500/20"
                  )}>
                    {d === "marketing" ? "营销" : d === "ip_building" ? "IP" : "流量"}
                  </Badge>
                ))
              })()}
              {(video.marketing_fast_score || 0) > 0 && <span className="text-[10px] text-orange-400">营{Math.round(video.marketing_fast_score)}</span>}
              {(video.ip_fast_score || 0) > 0 && <span className="text-[10px] text-violet-400">IP{Math.round(video.ip_fast_score)}</span>}
              {(video.traffic_fast_score || 0) > 0 && <span className="text-[10px] text-cyan-400">流{Math.round(video.traffic_fast_score)}</span>}
              {video.anomaly_flag && video.anomaly_flag !== "none" && (
                <Badge variant="outline" className={cn("text-[10px] h-5 px-2",
                  video.anomaly_flag === "breakout_hit" ? "border-emerald-500/50 text-emerald-400 bg-emerald-500/10" : "border-red-500/50 text-red-400 bg-red-500/10"
                )}>
                  {video.anomaly_flag === "breakout_hit" ? "爆款" : "骤降"}
                </Badge>
              )}
              {video.transcript_source && video.transcript_source !== "none" && (
                <Badge variant="outline" className={cn("text-[10px] h-5 px-2",
                  video.transcript_source === "subtitle" ? "border-green-500/50 text-green-400" :
                  (video.transcript_source === "asr" || video.transcript_source === "whisper") ? "border-blue-500/50 text-blue-400" :
                  "border-yellow-500/50 text-yellow-400"
                )}>
                  {video.transcript_source === "subtitle" ? "字幕" : (video.transcript_source === "asr" || video.transcript_source === "whisper") ? "AI识别" : "描述"}
                </Badge>
              )}
            </div>
          </div>

          {/* Metrics strip */}
          <div className="flex items-center gap-1 shrink-0">
            {[
              { icon: Heart, value: video.digg_count, label: "点赞", color: "text-rose-400" },
              { icon: MessageCircle, value: video.comment_count, label: "评论", color: video.comments_fetched_at ? "text-green-400" : "text-amber-400", onClick: () => setCommentDrawerOpen(true) },
              { icon: Share2, value: video.share_count, label: "转发", color: "text-green-400" },
              { icon: Bookmark, value: video.collect_count, label: "收藏", color: "text-purple-400" },
            ].map(({ icon: Icon, value, label, color, onClick }) => (
              <div
                key={label}
                className={cn(
                  "flex-1 flex items-center justify-center gap-1.5 py-2 rounded-lg bg-accent/20 border border-border/30",
                  onClick && "cursor-pointer hover:bg-accent/40 transition-colors"
                )}
                onClick={onClick}
              >
                <Icon className={cn("h-3.5 w-3.5", color)} />
                <span className="text-xs font-semibold tabular-nums">{formatCount(value)}</span>
                <span className="text-[10px] text-muted-foreground hidden xl:inline">{label}</span>
              </div>
            ))}
          </div>

          {/* Action buttons — inline row */}
          <div className="flex items-center gap-2 shrink-0">
            <Button size="sm" className="h-8 text-xs flex-1"
              onClick={() => { toast.info("正在提取语音文案..."); extractMutation.mutate() }}
              disabled={extractMutation.isPending}
            >
              <FileText className="h-3.5 w-3.5 mr-1.5" />
              {extractMutation.isPending ? "提取中..." : "提取文案"}
            </Button>
            <Button variant="outline" size="sm" className="h-8 text-xs" onClick={handleDownload}>
              <Download className="h-3.5 w-3.5 mr-1.5" /> 下载
            </Button>
            <CollectToLibraryButton videoId={Number(id)} />
          </div>

          {/* Trend + Transcript — stacked vertically, equal height, split remaining space */}
          <div className="flex flex-col gap-2.5 flex-1 min-h-0">
            {/* Trend Chart */}
            <Card className="border-border/40 flex flex-col min-h-[120px] flex-1">
              <CardHeader className="flex-row items-center justify-between py-2 px-3 shrink-0">
                <CardTitle className="text-xs font-medium flex items-center gap-1.5">
                  <BarChart3 className="h-3.5 w-3.5" /> 数据趋势
                </CardTitle>
              </CardHeader>
              <CardContent className="px-3 pb-2 flex-1 min-h-0 flex flex-col">
                {metrics.length >= 1 ? (
                  <>
                    <div className="flex-1 min-h-0">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={metrics}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#27273a" />
                          <XAxis dataKey="recorded_at" tick={{ fontSize: 9, fill: "#71717a" }} tickFormatter={formatXAxis} />
                          <YAxis tick={{ fontSize: 9, fill: "#71717a" }} width={36} />
                          <Tooltip
                            contentStyle={{ background: "#131320", border: "1px solid #27273a", borderRadius: "6px", fontSize: 10 }}
                            labelFormatter={(v) => formatDate(String(v))}
                          />
                          <Legend wrapperStyle={{ fontSize: 9 }} />
                          <Line type="monotone" dataKey="digg_count" name="赞" stroke="#f43f5e" strokeWidth={1.5} dot={metrics.length < 20} />
                          <Line type="monotone" dataKey="comment_count" name="评" stroke="#eab308" strokeWidth={1.5} dot={metrics.length < 20} />
                          <Line type="monotone" dataKey="share_count" name="转" stroke="#22c55e" strokeWidth={1.5} dot={metrics.length < 20} />
                          <Line type="monotone" dataKey="collect_count" name="藏" stroke="#a855f7" strokeWidth={1.5} dot={metrics.length < 20} />
                          {lastMetric && (
                            <>
                              <ReferenceDot x={lastMetric.recorded_at} y={lastMetric.digg_count} r={3} fill="#f43f5e" stroke="none" />
                              <ReferenceDot x={lastMetric.recorded_at} y={lastMetric.comment_count} r={3} fill="#eab308" stroke="none" />
                              <ReferenceDot x={lastMetric.recorded_at} y={lastMetric.share_count} r={3} fill="#22c55e" stroke="none" />
                              <ReferenceDot x={lastMetric.recorded_at} y={lastMetric.collect_count} r={3} fill="#a855f7" stroke="none" />
                            </>
                          )}
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                    {lastMetric && (
                      <div className="flex items-center justify-center gap-4 mt-1 text-[10px] text-muted-foreground shrink-0">
                        <span className="text-rose-400">赞 {formatCount(lastMetric.digg_count)}</span>
                        <span className="text-amber-400">评 {formatCount(lastMetric.comment_count)}</span>
                        <span className="text-green-400">转 {formatCount(lastMetric.share_count)}</span>
                        {lastMetric.collect_count != null && <span className="text-purple-400">藏 {formatCount(lastMetric.collect_count)}</span>}
                      </div>
                    )}
                  </>
                ) : (
                  <div className="flex-1 flex items-center justify-center text-xs text-muted-foreground">
                    暂无数据，刷新后将显示趋势
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Transcript */}
            <Card className="border-border/40 flex flex-col min-h-[120px] flex-1">
              <CardHeader className="flex-row items-center justify-between py-2 px-3 shrink-0">
                <CardTitle className="text-xs font-medium flex items-center gap-1.5">
                  <FileText className="h-3.5 w-3.5" /> 视频文案
                </CardTitle>
                {video.transcript && (
                  <Button variant="ghost" size="sm" className="h-6 text-[10px] gap-1 px-2" onClick={copyTranscript}>
                    {copied ? <Check className="h-3 w-3 text-green-400" /> : <Copy className="h-3 w-3" />}
                    {copied ? "已复制" : "复制"}
                  </Button>
                )}
              </CardHeader>
              <CardContent className="px-3 pb-2 flex-1 min-h-0 overflow-y-auto">
                {video.transcript ? (
                  <div className="bg-muted/30 rounded-md p-3">
                    <p className="text-[11px] text-muted-foreground mb-2 font-medium tabular-nums">字数:{video.transcript.replace(/\s/g, "").length}</p>
                    <pre className="text-xs whitespace-pre-wrap font-sans leading-relaxed text-foreground/80">{video.transcript}</pre>
                  </div>
                ) : (
                  <div className="h-full flex flex-col items-center justify-center text-muted-foreground">
                    <FileText className="h-5 w-5 mb-1 opacity-40" />
                    <p className="text-xs">尚未提取文案</p>
                    <p className="text-[10px] mt-0.5 opacity-60">点击上方「提取文案」开始</p>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      </div>

      <CommentDrawer
        open={commentDrawerOpen}
        onOpenChange={setCommentDrawerOpen}
        videoId={Number(id)}
        videoTitle={video.desc}
      />
    </div>
  )
}


function CollectToLibraryButton({ videoId }: { videoId: number }) {
  const queryClient = useQueryClient()
  const collectMut = useMutation({
    mutationFn: () => libraryApi.collectVideo({ video_id: videoId }),
    onSuccess: () => {
      toast.success("已收藏到素材库")
      queryClient.invalidateQueries({ queryKey: ["library-assets"] })
    },
    onError: (err: Error) => {
      if (err.message?.includes("已存在")) {
        toast.info("该视频已在素材库中")
      } else {
        toast.error("收藏失败: " + err.message)
      }
    },
  })

  return (
    <Button
      variant="outline"
      size="sm"
      className="h-8 text-[11px]"
      onClick={() => collectMut.mutate()}
      disabled={collectMut.isPending}
    >
      {collectMut.isPending ? (
        <><Loader2 className="h-3 w-3 mr-1 animate-spin" />收藏中</>
      ) : (
        <><BookmarkPlus className="h-3 w-3 mr-1" />收藏素材</>
      )}
    </Button>
  )
}
