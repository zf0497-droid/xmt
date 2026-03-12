import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { Heart, MessageCircle, Share2, Bookmark, Play, Radio, Clock, Target, TrendingUp } from "lucide-react"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { formatCount, formatDate } from "@/lib/utils"
import { toast } from "sonner"

interface VideoCardProps {
  video: any
  selected?: boolean
  onSelect?: (id: number) => void
  onClick?: () => void
}

function formatDuration(seconds: number): string {
  const m = Math.floor(seconds / 60)
  const s = seconds % 60
  return `${m}:${s.toString().padStart(2, '0')}`
}

export function VideoCard({ video, selected, onSelect, onClick }: VideoCardProps) {
  const navigate = useNavigate()
  const [isHovering, setIsHovering] = useState(false)
  const [isMonitoring, setIsMonitoring] = useState(video.is_monitoring || false)

  const intentCount = 0
  const totalEngagement = video.digg_count + video.comment_count + video.share_count + video.collect_count
  const intentRate = totalEngagement > 0 ? ((intentCount / totalEngagement) * 100).toFixed(1) : '0.0'

  const toggleMonitoring = async (e: React.MouseEvent) => {
    e.stopPropagation()
    // TODO: 调用API切换监控状态
    setIsMonitoring(!isMonitoring)
    toast.success(isMonitoring ? "已取消监控" : "已开启监控")
  }

  return (
    <Card className="overflow-hidden hover:shadow-lg transition-all duration-300 border-border/50">
      {/* 1. 封面 */}
      <div
        className="relative aspect-[3/4] bg-gradient-to-br from-muted to-muted/50 cursor-pointer overflow-hidden group"
        onClick={onClick || (() => navigate(`/videos/${video.id}`))}
        onMouseEnter={() => setIsHovering(true)}
        onMouseLeave={() => setIsHovering(false)}
      >
        {video.cover_url ? (
          <>
            <img
              src={video.cover_url}
              alt=""
              className="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
            />
            {isHovering && video.video_url && (
              <video
                src={video.video_url}
                autoPlay
                loop
                muted
                className="absolute inset-0 w-full h-full object-cover"
              />
            )}
          </>
        ) : (
          <div className="w-full h-full flex items-center justify-center">
            <Play className="h-12 w-12 text-muted-foreground/30" />
          </div>
        )}

        {/* 选择框 */}
        {onSelect && (
          <div
            className="absolute top-2 left-2 z-10"
            onClick={(e) => { e.stopPropagation(); onSelect(video.id) }}
          >
            <div className={`w-5 h-5 rounded border-2 flex items-center justify-center cursor-pointer backdrop-blur-sm transition-all ${
              selected ? "bg-primary border-primary scale-110" : "border-white/80 bg-black/20 hover:bg-black/40"
            }`}>
              {selected && <span className="text-white text-xs font-bold">✓</span>}
            </div>
          </div>
        )}

        {/* 4. 时间：发布时间（左）+ 视频时长（右） */}
        <div className="absolute bottom-2 left-2 right-2 flex items-center justify-between">
          <div className="bg-black/75 backdrop-blur-sm text-white text-xs px-2 py-1 rounded-md font-medium">
            {formatDate(video.publish_time)}
          </div>
          {video.duration > 0 && (
            <div className="bg-black/75 backdrop-blur-sm text-white text-xs px-2 py-1 rounded-md font-medium flex items-center gap-1">
              <Clock className="h-3 w-3" />
              {formatDuration(video.duration)}
            </div>
          )}
        </div>
      </div>

      {/* 信息区 */}
      <div className="p-2 space-y-1.5">
        {/* 2. 标题话题+描述 */}
        <p
          className="text-xs font-medium line-clamp-2 leading-snug cursor-pointer hover:text-primary transition-colors"
          onClick={onClick || (() => navigate(`/videos/${video.id}`))}
        >
          {video.desc || "无标题"}
        </p>

        {/* 3. 互动数据 + 意向数据 */}
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <span className="flex items-center gap-0.5 hover:text-red-500 transition-colors">
            <Heart className="h-3 w-3" />
            {formatCount(video.digg_count)}
          </span>
          <span className="flex items-center gap-0.5 hover:text-blue-500 transition-colors">
            <MessageCircle className="h-3 w-3" />
            {formatCount(video.comment_count)}
          </span>
          <span className="flex items-center gap-0.5 hover:text-yellow-500 transition-colors">
            <Bookmark className="h-3 w-3" />
            {formatCount(video.collect_count)}
          </span>
          <span className="flex items-center gap-0.5 hover:text-green-500 transition-colors">
            <Share2 className="h-3 w-3" />
            {formatCount(video.share_count)}
          </span>
          <span className="flex items-center gap-0.5 hover:text-purple-500 transition-colors" title="意向数">
            <Target className="h-3 w-3" />
            {intentCount}
          </span>
          <span className="flex items-center gap-0.5 hover:text-orange-500 transition-colors" title="意向率">
            <TrendingUp className="h-3 w-3" />
            {intentRate}%
          </span>
        </div>

        {/* 5. 作者信息 */}
        <div className="flex items-center gap-1.5 p-1.5 -mx-1.5 rounded-lg hover:bg-muted/50 transition-colors">
          <img
            src={video.author_avatar || "/placeholder-avatar.png"}
            alt=""
            className="w-6 h-6 rounded-full ring-1 ring-background cursor-pointer"
            onClick={(e) => {
              e.stopPropagation()
              navigate(`/authors/${video.author_id}`)
            }}
          />
          <div
            className="flex-1 min-w-0 cursor-pointer"
            onClick={(e) => {
              e.stopPropagation()
              navigate(`/authors/${video.author_id}`)
            }}
          >
            <div className="text-xs font-medium truncate hover:text-primary transition-colors">
              {video.author_nickname}
            </div>
            <div className="text-[10px] text-muted-foreground leading-tight">
              作品 {video.total_video_count || 0} · 粉丝 {formatCount(video.author_follower_count || 0)} · 获赞 {formatCount(video.author_total_favorited || 0)}
              {video.author_location && ` · ${video.author_location}`}
            </div>
          </div>
          <Button
            size="sm"
            variant={isMonitoring ? "default" : "outline"}
            className="h-6 text-[10px] px-1.5"
            onClick={toggleMonitoring}
          >
            <Radio className="h-2.5 w-2.5 mr-0.5" />
            {isMonitoring ? "监控中" : "监控"}
          </Button>
        </div>
      </div>
    </Card>
  )
}
