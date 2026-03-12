/**
 * VideoDetailSheet — 作品详情抽屉（与 /videos/:id 标准模板结构一致）
 *
 * 用于搜索发现等尚未入库的作品预览，区块顺序与 VideoDetail 页一致：
 * 封面 → 作者+发布时间 → 描述 → 互动指标(赞/评/转/藏) → 视频文案(复制文案) → 操作。
 * 点击「查看完整详情」导入后跳转至标准作品详情页 /videos/:id。
 */

import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription,
} from "@/components/ui/sheet"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import {
  Heart, MessageCircle, Share2, Bookmark, Play, Eye, Copy, Check,
  Users, UserPlus, UserMinus, ExternalLink, CheckCircle2, Loader2,
  Sparkles, Download, FileText,
} from "lucide-react"
import { libraryApi, videosApi } from "@/lib/api"
import { formatCount } from "@/lib/utils"
import { toast } from "sonner"

// ── Helpers ──

function parsePublishDate(pt: any): string {
  if (!pt) return "未知"
  const ts = typeof pt === "number" ? pt : new Date(String(pt)).getTime() / 1000
  if (isNaN(ts) || ts <= 0) return String(pt)
  const d = ts > 1e10 ? new Date(ts) : new Date(ts * 1000)
  return d.toLocaleDateString("zh-CN", { year: "numeric", month: "long", day: "numeric" })
    + " " + d.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })
}

function formatDuration(seconds: number): string | null {
  if (!seconds || seconds <= 0) return null
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
}

// ── Props ──

export interface VideoDetailSheetProps {
  /** Video data object (from search results or video library). null = closed. */
  video: any
  /** Close handler */
  onClose: () => void
  /** Add author to monitor list */
  onAddAuthor?: (secUid: string) => void
  /** Remove author from monitor list */
  onRemoveAuthor?: (secUid: string) => void
  /** Loading state for add author */
  isAdding?: boolean
  /** Loading state for remove author */
  isRemoving?: boolean
}

// ── Component ──

export default function VideoDetailSheet({
  video,
  onClose,
  onAddAuthor,
  onRemoveAuthor,
  isAdding = false,
  isRemoving = false,
}: VideoDetailSheetProps) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [copied, setCopied] = useState(false)

  // Import from search and navigate to full video detail page
  const importMut = useMutation({
    mutationFn: () => {
      const author = video.author || {}
      return videosApi.importFromSearch({
        aweme_id: video.aweme_id || "",
        desc: video.desc || "",
        cover_url: video.cover_url || "",
        video_url: video.video_url || "",
        duration: video.duration || 0,
        author_sec_uid: author.sec_uid || video.author_sec_uid || "",
        author_nickname: author.nickname || video.author_nickname || "",
        author_avatar_url: author.avatar_url || "",
        author_follower_count: author.follower_count || 0,
        digg_count: video.digg_count || 0,
        comment_count: video.comment_count || 0,
        share_count: video.share_count || 0,
        collect_count: video.collect_count || 0,
        play_count: video.play_count || 0,
        publish_time: video.publish_time || video.create_time || 0,
      })
    },
    onSuccess: (data: any) => {
      if (data?.video_id) {
        onClose()
        navigate(`/videos/${data.video_id}`)
      }
    },
    onError: (e: any) => {
      toast.error(e?.message || "导入失败")
    },
  })

  // Collect to viral library mutation
  const collectMut = useMutation({
    mutationFn: () => {
      const author = video.author || {}
      return libraryApi.collectSearchItem({
        aweme_id: video.aweme_id || "",
        desc: video.desc || "",
        cover_url: video.cover_url || "",
        duration: video.duration || 0,
        author_nickname: author.nickname || video.author_nickname || "",
        author_sec_uid: author.sec_uid || video.author_sec_uid || "",
        author_avatar_url: author.avatar_url || "",
        author_follower_count: author.follower_count || 0,
        digg_count: video.digg_count || 0,
        comment_count: video.comment_count || 0,
        share_count: video.share_count || 0,
        collect_count: video.collect_count || 0,
        play_count: video.play_count || 0,
      })
    },
    onSuccess: () => {
      toast.success("已加入爆款素材库")
      queryClient.invalidateQueries({ queryKey: ["library"] })
    },
    onError: (e: any) => {
      toast.error(e?.message || "加入素材库失败")
    },
  })

  if (!video) return null

  const author = video.author || {}
  const monitored = author.is_monitored
  const publishDate = parsePublishDate(video.publish_time || video.create_time)
  const durationStr = formatDuration(video.duration)

  const copyDesc = async () => {
    try {
      await navigator.clipboard.writeText(video.desc || "")
      setCopied(true)
      toast.success("已复制文案")
      setTimeout(() => setCopied(false), 2000)
    } catch {
      toast.error("复制失败")
    }
  }

  return (
    <Sheet open={!!video} onOpenChange={(open) => !open && onClose()}>
      <SheetContent side="right" className="w-full sm:max-w-xl overflow-y-auto p-0">
        {/* Cover Image */}
        <div className="relative bg-black">
          {video.cover_url ? (
            <img
              src={video.cover_url}
              alt={video.desc}
              className="w-full max-h-[400px] object-contain"
            />
          ) : (
            <div className="w-full h-[300px] flex items-center justify-center bg-muted">
              <Play className="h-12 w-12 text-muted-foreground/30" />
            </div>
          )}
          {durationStr && (
            <span className="absolute bottom-3 right-3 text-xs bg-black/80 text-white px-2 py-1 rounded">
              {durationStr}
            </span>
          )}
        </div>

        <div className="p-5 space-y-5">
          {/* 1. 作者 + 发布时间（与标准作品详情页一致：作者行在前） */}
          <div className="flex items-center gap-3 rounded-lg border border-border/50 p-3 bg-muted/20">
            <div className="w-10 h-10 rounded-full bg-muted overflow-hidden flex-shrink-0">
              {(author.avatar_url || video.author_avatar) ? (
                <img src={author.avatar_url || video.author_avatar} alt="" className="w-full h-full object-cover" />
              ) : (
                <div className="w-full h-full flex items-center justify-center">
                  <Users className="h-5 w-5 text-muted-foreground" />
                </div>
              )}
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium truncate">{author.nickname || video.author_nickname || "未知博主"}</p>
              <p className="text-[11px] text-muted-foreground">发布于 {publishDate}</p>
            </div>
            {monitored && (
              <Badge variant="outline" className="text-[10px] border-green-500/40 text-green-400 shrink-0">
                <CheckCircle2 className="h-3 w-3 mr-0.5" /> 已监控
              </Badge>
            )}
          </div>

          {/* 2. 描述 */}
          <div>
            <p className="text-[13px] leading-relaxed text-foreground/90 whitespace-pre-wrap line-clamp-4">
              {video.desc || "无描述"}
            </p>
          </div>

          {/* 3. 互动指标（与标准页一致：点赞 / 评论 / 转发 / 收藏） */}
          <div className="grid grid-cols-4 gap-2">
            {[
              { icon: Heart, value: video.digg_count, label: "点赞", color: "text-rose-400" },
              { icon: MessageCircle, value: video.comment_count, label: "评论", color: "text-amber-400" },
              { icon: Share2, value: video.share_count, label: "转发", color: "text-green-400" },
              { icon: Bookmark, value: video.collect_count, label: "收藏", color: "text-purple-400" },
            ].map(({ icon: Icon, value, label, color }) => (
              <Card key={label} className="p-3 text-center">
                <Icon className={`h-4 w-4 mx-auto mb-1 ${color}`} />
                <p className="text-sm font-bold tabular-nums">{formatCount(value)}</p>
                <p className="text-[10px] text-muted-foreground">{label}</p>
              </Card>
            ))}
          </div>
          {video.play_count > 0 && (
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <Eye className="h-3.5 w-3.5" />
              <span>播放量 {formatCount(video.play_count)}</span>
            </div>
          )}

          {/* 4. 视频文案（与标准页一致：标题「视频文案」+「复制文案」按钮） */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-medium">视频文案</h3>
              <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={copyDesc}>
                {copied ? <Check className="h-3 w-3 mr-1 text-green-400" /> : <Copy className="h-3 w-3 mr-1" />}
                {copied ? "已复制" : "复制文案"}
              </Button>
            </div>
            <div className="bg-muted/30 rounded-lg p-3 max-h-[200px] overflow-y-auto border border-border/30">
              <p className="text-xs leading-relaxed whitespace-pre-wrap text-foreground/80">
                {video.desc || "无描述"}
              </p>
            </div>
          </div>

          {/* 作者扩展信息（粉丝/作品/获赞，与标准页一致放在文案下方） */}
          {author.follower_count > 0 && (
            <div className="grid grid-cols-3 gap-2 text-center text-xs py-2 border-t border-border/50">
              <div>
                <p className="font-medium text-foreground">{formatCount(author.follower_count)}</p>
                <p className="text-muted-foreground">粉丝</p>
              </div>
              <div>
                <p className="font-medium text-foreground">{author.aweme_count ?? "-"}</p>
                <p className="text-muted-foreground">作品</p>
              </div>
              <div>
                <p className="font-medium text-foreground">{formatCount(author.total_favorited)}</p>
                <p className="text-muted-foreground">获赞</p>
              </div>
            </div>
          )}

          {/* Action Buttons: Primary Row */}
          <div className="flex gap-2">
            {/* Monitor / Unmonitor */}
            {onAddAuthor && onRemoveAuthor && (author.sec_uid || video.author_sec_uid) && (
              monitored ? (
                <Button
                  variant="outline"
                  className="flex-1 border-destructive/30 text-destructive hover:bg-destructive/10"
                  onClick={() => onRemoveAuthor(author.sec_uid || video.author_sec_uid)}
                  disabled={isRemoving}
                >
                  {isRemoving ? <Loader2 className="h-4 w-4 mr-1.5 animate-spin" /> : <UserMinus className="h-4 w-4 mr-1.5" />}
                  取消监控
                </Button>
              ) : (
                <Button
                  variant="outline"
                  className="flex-1"
                  onClick={() => onAddAuthor(author.sec_uid || video.author_sec_uid)}
                  disabled={isAdding}
                >
                  {isAdding ? <Loader2 className="h-4 w-4 mr-1.5 animate-spin" /> : <UserPlus className="h-4 w-4 mr-1.5" />}
                  监控博主
                </Button>
              )
            )}

            {/* Collect to Viral Library */}
            <Button
              className="flex-1"
              variant={collectMut.isSuccess ? "secondary" : "default"}
              onClick={() => !collectMut.isSuccess && collectMut.mutate()}
              disabled={collectMut.isPending}
            >
              {collectMut.isPending ? (
                <Loader2 className="h-4 w-4 mr-1.5 animate-spin" />
              ) : collectMut.isSuccess ? (
                <CheckCircle2 className="h-4 w-4 mr-1.5 text-green-400" />
              ) : (
                <Sparkles className="h-4 w-4 mr-1.5" />
              )}
              {collectMut.isSuccess ? "已加入素材库" : "加入素材库"}
            </Button>
          </div>

          {/* View full detail */}
          <Button
            variant="outline"
            className="w-full border-primary/30 text-primary hover:bg-primary/10"
            onClick={() => importMut.mutate()}
            disabled={importMut.isPending}
          >
            {importMut.isPending ? (
              <Loader2 className="h-4 w-4 mr-1.5 animate-spin" />
            ) : (
              <FileText className="h-4 w-4 mr-1.5" />
            )}
            查看完整详情（无水印播放 / 文案提取 / 评论）
          </Button>

          {/* Secondary actions */}
          <div className="flex gap-2">
            <Button
              variant="outline"
              className="flex-1"
              onClick={() => window.open(`https://www.douyin.com/video/${video.aweme_id}`, "_blank")}
            >
              <ExternalLink className="h-4 w-4 mr-1.5" />
              在抖音打开
            </Button>

            {(author.sec_uid || video.author_sec_uid) && (
              <Button
                variant="ghost"
                className="flex-1"
                onClick={() => window.open(`https://www.douyin.com/user/${author.sec_uid || video.author_sec_uid}`, "_blank")}
              >
                <Users className="h-4 w-4 mr-1.5" />
                博主主页
              </Button>
            )}
          </div>
        </div>
      </SheetContent>
    </Sheet>
  )
}
