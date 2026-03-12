import { useQuery } from "@tanstack/react-query"
import { TrendingUp, Heart, MessageCircle, Play, Zap, Bookmark, UserCheck, Pencil, CheckCircle2 } from "lucide-react"
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card"
import { analyticsApi } from "@/lib/api"
import { formatCount, topicStatusLabel, topicStatusColor, videoNewness } from "@/lib/utils"
import { useNavigate } from "react-router-dom"

export function PotentialRanking() {
  const navigate = useNavigate()
  const { data, isLoading } = useQuery({
    queryKey: ["potential-ranking"],
    queryFn: () => analyticsApi.potentialRanking({ page_size: 10, days: 7 }),
    refetchInterval: 60000,
  })

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          <TrendingUp className="h-4.5 w-4.5 text-green-400" />
          潜力榜
          <span className="text-xs font-normal text-muted-foreground ml-1">7天内增速最快</span>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-1">
        {isLoading ? (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <div key={i} className="h-16 bg-muted animate-pulse rounded-lg" />
            ))}
          </div>
        ) : !data?.items?.length ? (
          <div className="py-8 text-center text-sm text-muted-foreground">暂无潜力数据</div>
        ) : (
          data.items.map((item: any, idx: number) => (
            <div
              key={item.id}
              onClick={() => navigate(`/videos/${item.id}`)}
              className="flex items-center gap-3 p-3 rounded-lg hover:bg-accent transition-colors cursor-pointer group"
            >
              {/* Rank */}
              <div className="w-6 text-center">
                {idx < 3 ? (
                  <span className="text-lg font-bold text-green-400">#{idx + 1}</span>
                ) : (
                  <span className="text-sm text-muted-foreground">#{idx + 1}</span>
                )}
              </div>

              {/* Cover */}
              <div className="relative w-12 h-16 rounded overflow-hidden bg-muted flex-shrink-0">
                {item.cover_url && (
                  <img src={item.cover_url} alt="" className="w-full h-full object-cover" />
                )}
                {/* NEW / 昨日 badge */}
                {(() => {
                  const newness = videoNewness(item.publish_time)
                  if (!newness) return null
                  const isToday = newness === "today"
                  return (
                    <div className={`absolute top-0 right-0 text-[7px] font-black px-1 rounded-bl ${
                      isToday ? "bg-green-500 text-white" : "bg-amber-500 text-black"
                    }`}>
                      {isToday ? "NEW" : "昨日"}
                    </div>
                  )
                })()}
                {/* Topic status mini badge on cover */}
                {item.topic_status && (
                  <div className="absolute bottom-0 left-0 right-0">
                    <span className={`flex items-center justify-center gap-0.5 text-[8px] font-semibold py-0.5 ${topicStatusColor(item.topic_status.status)}`}>
                      {item.topic_status.status === "saved" && <Bookmark className="h-2 w-2" />}
                      {item.topic_status.status === "selected" && <UserCheck className="h-2 w-2" />}
                      {item.topic_status.status === "in_progress" && <Pencil className="h-2 w-2" />}
                      {item.topic_status.status === "completed" && <CheckCircle2 className="h-2 w-2" />}
                      {topicStatusLabel(item.topic_status.status)}
                    </span>
                  </div>
                )}
              </div>

              {/* Info */}
              <div className="flex-1 min-w-0">
                <p className="text-sm truncate group-hover:text-primary transition-colors">
                  {item.desc || "无标题"}
                </p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  @{item.author_nickname}
                </p>
                <div className="flex items-center gap-3 mt-1.5 text-xs text-muted-foreground">
                  <span className="flex items-center gap-0.5"><Play className="h-3 w-3" />{formatCount(item.play_count)}</span>
                  <span className="flex items-center gap-0.5"><Heart className="h-3 w-3" />{formatCount(item.digg_count)}</span>
                  <span className="flex items-center gap-0.5"><MessageCircle className="h-3 w-3" />{formatCount(item.comment_count)}</span>
                </div>
              </div>

              {/* Velocity Score */}
              <div className="text-right flex-shrink-0">
                <div className="flex items-center gap-0.5 text-green-400">
                  <Zap className="h-3.5 w-3.5" />
                  <span className="text-lg font-bold">{item.velocity_score?.toFixed(0)}</span>
                </div>
                <div className="text-[10px] text-muted-foreground">增速分</div>
              </div>
            </div>
          ))
        )}
      </CardContent>
    </Card>
  )
}
