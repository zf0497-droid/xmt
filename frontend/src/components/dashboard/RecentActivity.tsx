import { useQuery } from "@tanstack/react-query"
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card"
import { analyticsApi } from "@/lib/api"
import { Activity } from "lucide-react"

export function RecentActivity() {
  const { data } = useQuery({
    queryKey: ["author-ranking"],
    queryFn: () => analyticsApi.authorRanking(10),
    refetchInterval: 60000,
  })

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          <Activity className="h-4.5 w-4.5 text-green-400" />
          博主活跃排行
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-1">
        {!data?.items?.length ? (
          <div className="py-8 text-center text-sm text-muted-foreground">暂无数据</div>
        ) : (
          data.items.map((item: any, idx: number) => (
            <div key={item.id} className="flex items-center gap-3 py-2 px-1">
              <span className="text-xs text-muted-foreground w-4">{idx + 1}</span>
              <div className="w-7 h-7 rounded-full bg-muted overflow-hidden flex-shrink-0">
                {item.avatar_url && <img src={item.avatar_url} alt="" className="w-full h-full object-cover" />}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm truncate">{item.nickname}</p>
              </div>
              <div className="text-right text-xs">
                <span className="text-primary font-medium">{item.avg_score?.toFixed(0)}</span>
                <span className="text-muted-foreground ml-1">分</span>
              </div>
              <div className="text-right text-xs text-muted-foreground w-16">
                {item.viral_videos}/{item.total_videos} 爆款
              </div>
            </div>
          ))
        )}
      </CardContent>
    </Card>
  )
}
