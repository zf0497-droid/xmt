import { useNavigate } from "react-router-dom"
import { Users as UsersIcon } from "lucide-react"
import { Card } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { formatCount } from "@/lib/utils"

interface AuthorCardProps {
  author: any
}

export function AuthorCard({ author }: AuthorCardProps) {
  const navigate = useNavigate()
  const viralRate = author.total_video_count > 0
    ? ((author.viral_video_count / author.total_video_count) * 100).toFixed(0)
    : "0"

  return (
    <Card
      className="p-5 hover:border-primary/30 transition-colors cursor-pointer"
      onClick={() => navigate(`/authors/${author.id}`)}
    >
      <div className="flex items-start gap-3.5">
        <div className="w-14 h-14 rounded-full bg-muted overflow-hidden flex-shrink-0">
          {author.avatar_url ? (
            <img src={author.avatar_url} alt={author.nickname} className="w-full h-full object-cover" />
          ) : (
            <div className="w-full h-full flex items-center justify-center text-muted-foreground">
              <UsersIcon className="h-6 w-6" />
            </div>
          )}
        </div>

        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <h3 className="text-base font-medium truncate hover:text-primary transition-colors">
              {author.nickname || "Unknown"}
            </h3>
            {author.group_name && author.group_name !== "default" && (
              <Badge variant="outline" className="text-xs py-0">{author.group_name}</Badge>
            )}
          </div>
          <p className="text-sm text-muted-foreground truncate mt-1">
            {author.unique_id ? `@${author.unique_id}` : author.signature || author.sec_uid}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-4 gap-3 mt-5 text-center">
        <div>
          <p className="text-base font-semibold">{formatCount(author.follower_count)}</p>
          <p className="text-xs text-muted-foreground mt-0.5">粉丝</p>
        </div>
        <div>
          <p className="text-base font-semibold">{author.total_video_count}</p>
          <p className="text-xs text-muted-foreground mt-0.5">视频</p>
        </div>
        <div>
          <p className="text-base font-semibold text-orange-400">{author.viral_video_count}</p>
          <p className="text-xs text-muted-foreground mt-0.5">爆款</p>
        </div>
        <div>
          <p className="text-base font-semibold text-primary">{viralRate}%</p>
          <p className="text-xs text-muted-foreground mt-0.5">爆款率</p>
        </div>
      </div>
    </Card>
  )
}
