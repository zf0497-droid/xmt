import { useState, useEffect } from "react"
import { useNavigate, useSearchParams } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { ArrowLeft, Users, TrendingUp, TrendingDown, X, Eye } from "lucide-react"
import { authorsApi } from "@/lib/api"
import { formatCount } from "@/lib/utils"

export default function AuthorCompare() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [authorIds, setAuthorIds] = useState<number[]>([])

  useEffect(() => {
    const ids = searchParams.get("ids")
    if (ids) {
      setAuthorIds(ids.split(",").map(Number).filter(Boolean))
    }
  }, [searchParams])

  const { data: compareData } = useQuery({
    queryKey: ["authors-compare", authorIds],
    queryFn: () => authorsApi.compare(authorIds),
    enabled: authorIds.length > 0,
  })

  const authors = compareData?.authors || []

  const removeAuthor = (id: number) => {
    const newIds = authorIds.filter(i => i !== id)
    if (newIds.length === 0) {
      navigate("/authors")
    } else {
      setAuthorIds(newIds)
      navigate(`/authors/compare?ids=${newIds.join(",")}`, { replace: true })
    }
  }

  if (authorIds.length === 0) {
    return (
      <div className="flex flex-col items-center py-20 text-muted-foreground">
        <p>请选择要对比的博主</p>
        <Button variant="outline" className="mt-4" onClick={() => navigate("/authors")}>
          返回博主库
        </Button>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="icon" onClick={() => navigate("/authors")}>
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <h1 className="text-xl font-bold">博主对比</h1>
          <Badge variant="secondary">{authors.length} 位博主</Badge>
        </div>
        <Button variant="outline" onClick={() => navigate("/authors")}>
          退出对比
        </Button>
      </div>

      <div className="border rounded-lg overflow-hidden">
        <table className="w-full">
          <thead className="bg-muted/50">
            <tr className="text-sm text-muted-foreground">
              <th className="text-left p-3 font-medium whitespace-nowrap">达人</th>
              <th className="text-left p-3 font-medium whitespace-nowrap">作品</th>
              <th className="text-left p-3 font-medium whitespace-nowrap">频率</th>
              <th className="text-left p-3 font-medium whitespace-nowrap">粉丝</th>
              <th className="text-left p-3 font-medium whitespace-nowrap">昨日增粉</th>
              <th className="text-left p-3 font-medium whitespace-nowrap">赞粉比</th>
              <th className="text-left p-3 font-medium whitespace-nowrap">平均意向</th>
              <th className="text-left p-3 font-medium whitespace-nowrap">意向率</th>
              <th className="text-left p-3 font-medium whitespace-nowrap">起号时间</th>
              <th className="text-right p-3 font-medium whitespace-nowrap">操作</th>
            </tr>
          </thead>
          <tbody>
            {authors.map((author: any) => (
              <tr key={author.id} className="border-t hover:bg-muted/30 transition-colors">
                <td className="p-3">
                  <div className="flex items-start gap-3">
                    <div className="w-10 h-10 rounded-full bg-muted overflow-hidden flex-shrink-0">
                      {author.avatar_url ? (
                        <img src={author.avatar_url} alt={author.nickname} className="w-full h-full object-cover" />
                      ) : (
                        <div className="w-full h-full flex items-center justify-center">
                          <Users className="h-4 w-4 text-muted-foreground" />
                        </div>
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{author.nickname || "Unknown"}</span>
                        {author.enterprise_verify_reason && (
                          <Badge variant="default" className="text-xs bg-blue-500">✓ 商家</Badge>
                        )}
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {author.unique_id ? `@${author.unique_id}` : author.sec_uid?.slice(0, 15)}
                      </p>
                      {author.signature && (
                        <p className="text-xs text-muted-foreground mt-1 leading-relaxed">{author.signature}</p>
                      )}
                      {author.ip_location && (
                        <p className="text-xs text-muted-foreground mt-1">📍 {author.ip_location}</p>
                      )}
                    </div>
                  </div>
                </td>
                <td className="p-3">
                  <span className="text-sm">{author.aweme_count || 0}</span>
                </td>
                <td className="p-3">
                  <span className="text-sm text-muted-foreground">-</span>
                </td>
                <td className="p-3">
                  <span className="text-sm">{formatCount(author.follower_count || 0)}</span>
                </td>
                <td className="p-3">
                  <div className="flex items-center gap-1">
                    <span className="text-sm">{author.yesterday_growth || '-'}</span>
                    {author.growth_trend !== undefined && author.growth_trend !== 0 && (
                      <>
                        {author.growth_trend > 0 && <TrendingUp className="h-3 w-3 text-green-500" />}
                        {author.growth_trend < 0 && <TrendingDown className="h-3 w-3 text-red-500" />}
                      </>
                    )}
                  </div>
                </td>
                <td className="p-3">
                  <span className="text-sm">
                    {author.follower_count > 0
                      ? ((author.total_favorited || 0) / author.follower_count).toFixed(1)
                      : '-'}
                  </span>
                </td>
                <td className="p-3">
                  <div className="flex items-center gap-1">
                    <span className="text-sm">{author.avg_intention_count?.toFixed(1) || '-'}</span>
                  </div>
                </td>
                <td className="p-3">
                  <span className="text-sm">{author.intention_work_rate?.toFixed(1) || '-'}%</span>
                </td>
                <td className="p-3">
                  <span className="text-xs text-muted-foreground">
                    {author.created_at ? new Date(author.created_at).toLocaleDateString('zh-CN') : '-'}
                  </span>
                </td>
                <td className="p-3">
                  <div className="flex items-center justify-end gap-1">
                    <Button
                      size="sm"
                      variant="ghost"
                      className="h-7 w-7 p-0"
                      onClick={() => navigate(`/authors/${author.id}`)}
                      title="查看详情"
                    >
                      <Eye className="h-3 w-3" />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      className="h-7 w-7 p-0 text-red-500 hover:text-red-600"
                      onClick={() => removeAuthor(author.id)}
                      title="退出对比"
                    >
                      <X className="h-3 w-3" />
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
