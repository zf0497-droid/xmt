import { useNavigate } from "react-router-dom"
import { Users as UsersIcon, TrendingUp, TrendingDown } from "lucide-react"
import { Card } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { formatCount } from "@/lib/utils"
import { GroupManagementDialog } from "./GroupManagementDialog"
import { ContentCreationDialog } from "./ContentCreationDialog"

interface AuthorCardProps {
  author: any
  onCompare?: (id: number) => void
  onCreateContent?: (id: number) => void
}

export function AuthorCard({ author, onCompare, onCreateContent }: AuthorCardProps) {
  const navigate = useNavigate()

  const likeFollowerRatio = author.follower_count > 0
    ? (author.total_favorited / author.follower_count).toFixed(1)
    : "0"

  return (
    <Card className="p-4 hover:border-primary/30 transition-colors">
      {/* 基础信息 */}
      <div className="flex items-start gap-3 mb-4">
        <div
          className="w-12 h-12 rounded-full bg-muted overflow-hidden flex-shrink-0 cursor-pointer"
          onClick={() => navigate(`/authors/${author.id}`)}
        >
          {author.avatar_url ? (
            <img src={author.avatar_url} alt={author.nickname} className="w-full h-full object-cover" />
          ) : (
            <div className="w-full h-full flex items-center justify-center text-muted-foreground">
              <UsersIcon className="h-5 w-5" />
            </div>
          )}
        </div>

        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <h3
              className="text-sm font-medium truncate hover:text-primary transition-colors cursor-pointer"
              onClick={() => navigate(`/authors/${author.id}`)}
            >
              {author.nickname || "Unknown"}
            </h3>
            {author.groups?.map((g: string) => (
              <Badge key={g} variant="outline" className="text-xs py-0">{g}</Badge>
            ))}
          </div>
          <p className="text-xs text-muted-foreground truncate">
            {author.unique_id ? `@${author.unique_id}` : author.sec_uid?.slice(0, 20)}
          </p>
        </div>
      </div>

      {/* 统计数据 */}
      <div className="grid grid-cols-4 gap-2 text-center text-xs mb-3">
        <div>
          <p className="font-semibold">{author.total_video_count}</p>
          <p className="text-muted-foreground">作品数</p>
        </div>
        <div>
          <p className="font-semibold">{formatCount(author.follower_count)}</p>
          <p className="text-muted-foreground">粉丝</p>
        </div>
        <div>
          <div className="flex items-center justify-center gap-1">
            <p className="font-semibold">{author.yesterday_growth || 0}</p>
            {author.growth_trend > 0 && <TrendingUp className="h-3 w-3 text-green-500" />}
            {author.growth_trend < 0 && <TrendingDown className="h-3 w-3 text-red-500" />}
          </div>
          <p className="text-muted-foreground">昨日增粉</p>
        </div>
        <div>
          <p className="font-semibold">{likeFollowerRatio}</p>
          <p className="text-muted-foreground">赞粉比</p>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2 text-center text-xs mb-3">
        <div>
          <p className="font-semibold text-primary">{author.avg_intention_count?.toFixed(1) || 0}</p>
          <p className="text-muted-foreground">平均意向数</p>
        </div>
        <div>
          <p className="font-semibold text-orange-500">{author.intention_work_rate?.toFixed(1) || 0}%</p>
          <p className="text-muted-foreground">意向作品率</p>
        </div>
      </div>

      {/* 操作按钮 */}
      <div className="flex gap-2">
        <Button size="sm" variant="outline" className="flex-1 h-7 text-xs" onClick={() => onCompare?.(author.id)}>
          PK
        </Button>
        <ContentCreationDialog
          authorId={author.id}
          authorName={author.nickname || "Unknown"}
          trigger={
            <Button size="sm" variant="outline" className="flex-1 h-7 text-xs">
              创作
            </Button>
          }
        />
        <GroupManagementDialog
          authorId={author.id}
          authorName={author.nickname || "Unknown"}
          trigger={
            <Button size="sm" variant="outline" className="flex-1 h-7 text-xs">
              分组
            </Button>
          }
        />
        <Button size="sm" variant={author.is_monitoring ? "default" : "outline"} className="flex-1 h-7 text-xs">
          {author.is_monitoring ? "监控中" : "监控"}
        </Button>
      </div>
    </Card>
  )
}
