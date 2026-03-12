/**
 * CommentDrawer - Sheet component to display video comments.
 * Fetches comments on open; supports refresh and reply toggling.
 */

import { useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import { Button } from "@/components/ui/button"
import { Loader2, RefreshCw, ThumbsUp, ChevronDown, ChevronUp, MapPin, MessageCircle } from "lucide-react"
import { commentsApi } from "@/lib/api"
import { cn } from "@/lib/utils"

interface CommentReply {
  comment_id: string
  text: string
  user_nickname: string
  user_avatar_url: string
  user_sec_uid: string
  digg_count: number
  reply_count: number
  create_time: string | null
  ip_location: string
}

interface CommentItem {
  comment_id: string
  text: string
  user_nickname: string
  user_avatar_url: string
  user_sec_uid: string
  digg_count: number
  reply_count: number
  create_time: string | null
  ip_location: string
  replies: CommentReply[]
}

interface CommentData {
  total: number
  total_with_replies: number
  fetched_at: string | null
  comments: CommentItem[]
}

interface CommentDrawerProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  videoId: number | null
  videoTitle?: string
}

function formatTime(iso: string | null): string {
  if (!iso) return ""
  try {
    const d = new Date(iso)
    const now = new Date()
    const diff = now.getTime() - d.getTime()
    const minutes = Math.floor(diff / 60000)
    if (minutes < 60) return `${minutes}分钟前`
    const hours = Math.floor(minutes / 60)
    if (hours < 24) return `${hours}小时前`
    const days = Math.floor(hours / 24)
    if (days < 30) return `${days}天前`
    return d.toLocaleDateString("zh-CN")
  } catch {
    return ""
  }
}

function CommentRow({ comment, isReply = false }: { comment: CommentReply; isReply?: boolean }) {
  return (
    <div className={cn("flex gap-3", isReply ? "pl-10 py-2" : "py-3")}>
      {/* Avatar */}
      <div className="flex-shrink-0">
        {comment.user_avatar_url ? (
          <img
            src={comment.user_avatar_url}
            alt=""
            className={cn("rounded-full object-cover", isReply ? "w-7 h-7" : "w-9 h-9")}
            loading="lazy"
          />
        ) : (
          <div className={cn(
            "rounded-full bg-muted flex items-center justify-center text-muted-foreground text-xs font-medium",
            isReply ? "w-7 h-7" : "w-9 h-9"
          )}>
            {(comment.user_nickname || "?")[0]}
          </div>
        )}
      </div>

      {/* Content */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <span className="font-medium text-foreground/80 truncate max-w-[140px]">
            {comment.user_nickname || "匿名用户"}
          </span>
          {comment.ip_location && (
            <span className="flex items-center gap-0.5">
              <MapPin className="w-3 h-3" />
              {comment.ip_location}
            </span>
          )}
          <span>{formatTime(comment.create_time)}</span>
        </div>
        <p className={cn("mt-1 text-foreground break-words", isReply ? "text-xs" : "text-sm")}>
          {comment.text}
        </p>
        <div className="flex items-center gap-3 mt-1.5 text-xs text-muted-foreground">
          <span className="flex items-center gap-1">
            <ThumbsUp className="w-3 h-3" />
            {comment.digg_count > 0 ? comment.digg_count.toLocaleString() : ""}
          </span>
        </div>
      </div>
    </div>
  )
}

function TopLevelComment({ comment }: { comment: CommentItem }) {
  const [showReplies, setShowReplies] = useState(false)
  const hasReplies = comment.replies && comment.replies.length > 0

  return (
    <div className="border-b border-border/50 last:border-b-0">
      <CommentRow comment={comment} />

      {/* Reply toggle */}
      {hasReplies && (
        <div className="pl-10 pb-2">
          <button
            onClick={() => setShowReplies(!showReplies)}
            className="flex items-center gap-1 text-xs text-primary hover:text-primary/80 transition-colors"
          >
            {showReplies ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
            {showReplies
              ? "收起回复"
              : `展开 ${comment.replies.length} 条回复${comment.reply_count > comment.replies.length ? ` (共 ${comment.reply_count} 条)` : ""}`
            }
          </button>

          {showReplies && (
            <div className="mt-1 border-l-2 border-primary/10 pl-2">
              {comment.replies.map((r) => (
                <CommentRow key={r.comment_id} comment={r} isReply />
              ))}
              {comment.reply_count > comment.replies.length && (
                <div className="py-1.5 text-[10px] text-muted-foreground/60">
                  已获取 {comment.replies.length}/{comment.reply_count} 条回复
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Show reply count hint if there are replies but none were fetched */}
      {comment.reply_count > 0 && !hasReplies && (
        <div className="pl-10 pb-2 text-xs text-muted-foreground">
          共 {comment.reply_count} 条回复
        </div>
      )}
    </div>
  )
}

export default function CommentDrawer({ open, onOpenChange, videoId, videoTitle }: CommentDrawerProps) {
  const queryClient = useQueryClient()
  const [refreshing, setRefreshing] = useState(false)

  const { data, isLoading, isError, error, refetch } = useQuery<CommentData>({
    queryKey: ["video-comments", videoId],
    queryFn: () => commentsApi.list(videoId!, false),
    enabled: open && videoId !== null,
    staleTime: 2 * 60 * 60 * 1000, // 2 hours
  })

  const handleRefresh = async () => {
    if (!videoId) return
    setRefreshing(true)
    try {
      // Force re-fetch from Douyin
      const fresh = await commentsApi.list(videoId, true)
      queryClient.setQueryData(["video-comments", videoId], fresh)
    } catch {
      // fallback: just refetch from cache
      refetch()
    } finally {
      setRefreshing(false)
    }
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="w-full sm:max-w-lg overflow-y-auto p-0">
        <SheetHeader className="sticky top-0 z-10 bg-card/95 backdrop-blur-sm border-b px-5 py-4">
          <div className="flex items-center justify-between">
            <SheetTitle className="flex items-center gap-2 text-base">
              <MessageCircle className="w-5 h-5" />
              评论
              {data && (
                <span className="text-sm font-normal text-muted-foreground">
                  ({data.total_with_replies} 条
                  {data.total_with_replies > data.total && (
                    <span className="text-[11px]"> = {data.total} 条评论 + {data.total_with_replies - data.total} 条回复</span>
                  )})
                </span>
              )}
            </SheetTitle>
            <Button
              variant="ghost"
              size="sm"
              onClick={handleRefresh}
              disabled={refreshing || isLoading}
              className="h-8 gap-1 text-xs"
            >
              <RefreshCw className={cn("w-3.5 h-3.5", (refreshing || isLoading) && "animate-spin")} />
              刷新
            </Button>
          </div>
          {videoTitle && (
            <p className="text-xs text-muted-foreground truncate mt-1">{videoTitle}</p>
          )}
          {data?.fetched_at && (
            <p className="text-[10px] text-muted-foreground/60 mt-0.5">
              数据获取于 {new Date(data.fetched_at).toLocaleString("zh-CN")}
            </p>
          )}
        </SheetHeader>

        <div className="px-5 py-2">
          {/* Loading */}
          {isLoading && (
            <div className="flex flex-col items-center justify-center py-20 gap-3 text-muted-foreground">
              <Loader2 className="w-8 h-8 animate-spin" />
              <span className="text-sm">正在获取评论数据...</span>
              <span className="text-xs">首次获取可能需要一些时间</span>
            </div>
          )}

          {/* Error */}
          {isError && (
            <div className="flex flex-col items-center justify-center py-20 gap-3 text-destructive">
              <span className="text-sm">获取评论失败</span>
              <span className="text-xs text-muted-foreground">
                {(error as any)?.message || "未知错误"}
              </span>
              <Button variant="outline" size="sm" onClick={() => refetch()}>
                重试
              </Button>
            </div>
          )}

          {/* Empty */}
          {!isLoading && !isError && data && data.comments.length === 0 && (
            <div className="flex flex-col items-center justify-center py-20 gap-3 text-muted-foreground">
              <MessageCircle className="w-10 h-10 opacity-30" />
              <span className="text-sm">暂无评论数据</span>
            </div>
          )}

          {/* Comment list */}
          {!isLoading && !isError && data && data.comments.length > 0 && (
            <div>
              {data.comments.map((c) => (
                <TopLevelComment key={c.comment_id} comment={c} />
              ))}
            </div>
          )}
        </div>
      </SheetContent>
    </Sheet>
  )
}
