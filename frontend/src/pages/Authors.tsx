import { useState, useCallback, useMemo, useRef, useEffect } from "react"
import { useNavigate } from "react-router-dom"
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query"
import { Loader2, GitCompare, X, Users, TrendingUp, TrendingDown, Download, Settings, Eye, EyeOff, Filter, Trash2, RefreshCw } from "lucide-react"
import { authorsApi } from "@/lib/api"
import { useInfiniteScroll } from "@/hooks/useInfiniteScroll"
import { applyAuthorFilters, sortAuthors } from "@/lib/authorFilters"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { AddAuthorDialog } from "@/components/authors/AddAuthorDialog"
import { GroupManagementDialog } from "@/components/authors/GroupManagementDialog"
import { ContentCreationDialog } from "@/components/authors/ContentCreationDialog"
import { formatCount } from "@/lib/utils"
import type { AuthorSortField, SortOrder, AuthorFilters } from "@/components/author/AuthorFilterBar"

function AuthorSyncMenu({ authorId, onSync }: { authorId: number; onSync: (id: number, type: 'info' | 'videos' | 'comments') => void }) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  // Close on outside click
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  return (
    <div ref={ref} className="relative">
      <button
        className="h-7 w-7 flex items-center justify-center hover:bg-muted rounded transition-colors"
        onClick={() => setOpen(v => !v)}
        title="同步数据"
      >
        <RefreshCw className="h-3 w-3" />
      </button>
      {open && (
        <div className="absolute right-0 top-8 z-50 bg-popover border rounded-md shadow-md text-sm min-w-[130px]">
          <button
            className="w-full text-left px-3 py-2 hover:bg-muted transition-colors"
            onClick={() => { onSync(authorId, 'info'); setOpen(false) }}
          >
            刷新作者信息
          </button>
          <button
            className="w-full text-left px-3 py-2 hover:bg-muted transition-colors"
            onClick={() => { onSync(authorId, 'videos'); setOpen(false) }}
          >
            刷新作品列表
          </button>
        </div>
      )}
    </div>
  )
}

export default function Authors() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [sortField, setSortField] = useState<string>("follower_count")
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("desc")

  const handleSort = (field: string) => {
    if (sortField === field) {
      setSortOrder(sortOrder === "asc" ? "desc" : "asc")
    } else {
      setSortField(field)
      setSortOrder("desc")
    }
  }
  const [filters, setFilters] = useState<AuthorFilters>()
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set())
  const [selectedGroup, setSelectedGroup] = useState<string | null>(null)

  // Filter states
  const [createdDays, setCreatedDays] = useState<number | null>(null)
  const [followerRange, setFollowerRange] = useState<string | null>(null)
  const [locationSearch, setLocationSearch] = useState("")
  const [authorSearch, setAuthorSearch] = useState("")
  const [monitoringFilter, setMonitoringFilter] = useState<boolean | null>(null)

  const handleClearAll = async () => {
    if (!confirm("确定要清空所有博主吗？此操作不可恢复！")) return
    try {
      await authorsApi.clearAll()
      queryClient.invalidateQueries({ queryKey: ["authors"] })
      setSelectedIds(new Set())
      toast.success("已清空所有博主")
    } catch (error: any) {
      toast.error(error.message || "清空失败")
    }
  }

  const toggleMonitoring = async (authorId: number, currentStatus: boolean) => {
    try {
      await authorsApi.update(authorId, { is_monitoring: !currentStatus })
      queryClient.invalidateQueries({ queryKey: ["authors"] })
      toast.success(currentStatus ? "已取消监控" : "已开启监控")
    } catch (error: any) {
      toast.error(error.message || "操作失败")
    }
  }

  const {
    data,
    isLoading,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: ["authors", sortField, sortOrder, followerRange, locationSearch, authorSearch, monitoringFilter, selectedGroup, createdDays],
    queryFn: ({ pageParam = 1 }) => {
      const params: Record<string, any> = {
        page: pageParam,
        page_size: 20,
        sort_by: sortField,
        sort_order: sortOrder,
      }
      if (authorSearch) params.search = authorSearch
      if (locationSearch) params.location = locationSearch
      if (monitoringFilter !== null) params.monitoring = monitoringFilter
      if (selectedGroup) params.group = selectedGroup
      if (createdDays !== null) params.created_days = createdDays
      if (followerRange) {
        const rangeMap: Record<string, [number | undefined, number | undefined]> = {
          '<1000': [undefined, 999],
          '1000-3000': [1000, 2999],
          '3000-5000': [3000, 4999],
          '5000-10000': [5000, 9999],
          '>10000': [10000, undefined],
        }
        const [min, max] = rangeMap[followerRange] || [undefined, undefined]
        if (min !== undefined) params.follower_min = min
        if (max !== undefined) params.follower_max = max
      }
      return authorsApi.list(params)
    },
    getNextPageParam: (lastPage: any) =>
      lastPage.page < lastPage.total_pages ? lastPage.page + 1 : undefined,
    initialPageParam: 1,
    refetchInterval: 30000,
  })

  const authors = data?.pages.flatMap((p: any) => p.items) || []
  const total = data?.pages[0]?.total || 0

  const allGroups = useMemo(() => {
    const groupSet = new Set<string>()
    authors.forEach((author: any) => {
      author.groups?.forEach((g: string) => groupSet.add(g))
    })
    return Array.from(groupSet).sort()
  }, [authors])

  // 筛选和排序已由后端处理，前端直接使用返回数据
  const filteredAndSortedAuthors = authors

  const loadMore = useCallback(() => {
    if (hasNextPage && !isFetchingNextPage) fetchNextPage()
  }, [hasNextPage, isFetchingNextPage, fetchNextPage])

  const sentinelRef = useInfiniteScroll(loadMore, hasNextPage === true && !isFetchingNextPage)

  // Check if any filters are active
  const hasActiveFilters = createdDays !== null || followerRange !== null || locationSearch !== "" || authorSearch !== "" || monitoringFilter !== null || selectedGroup !== null
  const displayCount = total

  const toggleSelection = useCallback((id: number) => {
    setSelectedIds(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }, [])

  const handleBatchDelete = async () => {
    if (selectedIds.size === 0) {
      toast.error("请先选择要删除的博主")
      return
    }
    if (!confirm(`确定要删除选中的 ${selectedIds.size} 个博主吗？`)) return

    try {
      await Promise.all(Array.from(selectedIds).map(id => authorsApi.delete(id)))
      queryClient.invalidateQueries({ queryKey: ["authors"] })
      setSelectedIds(new Set())
      toast.success("删除成功")
    } catch (error: any) {
      toast.error(error.message || "删除失败")
    }
  }

  const compareSelected = useCallback(() => {
    if (selectedIds.size === 0) {
      toast.error("请至少选择一个博主")
      return
    }
    navigate(`/authors/compare?ids=${Array.from(selectedIds).join(",")}`)
  }, [selectedIds, navigate])

  const handleCompare = useCallback((id: number) => {
    navigate(`/authors/compare?ids=${id}`)
  }, [navigate])

  const triggerAuthorSync = async (authorId: number, type: 'info' | 'videos' | 'comments') => {
    try {
      const endpoint = type === 'info'
        ? `/api/sync/author/${authorId}/info`
        : type === 'videos'
        ? `/api/sync/author/${authorId}/videos`
        : null

      if (!endpoint) return
      const res = await fetch(endpoint, { method: 'POST' })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      toast.success('已加入同步队列')
    } catch (err: any) {
      toast.error(err.message || '同步失败')
    }
  }

  return (
    <div className="space-y-4">
      {/* 筛选功能 */}
      <div className="flex items-center gap-2 flex-wrap pb-3 border-b">
        {/* 分组标签 */}
        <div className="flex items-center gap-1">
          <button
            onClick={() => setSelectedGroup(null)}
            className={`px-3 py-1 text-xs font-medium rounded transition-colors ${
              selectedGroup === null
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:text-foreground hover:bg-muted"
            }`}
          >
            全部 ({displayCount})
          </button>
          {allGroups.map((group) => (
            <button
              key={group}
              onClick={() => setSelectedGroup(group)}
              className={`px-3 py-1 text-xs font-medium rounded transition-colors ${
                selectedGroup === group
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground hover:bg-muted"
              }`}
            >
              {group}
            </button>
          ))}
        </div>

        <div className="h-4 w-px bg-border" />

        {/* 起号时间 */}
        <div className="flex items-center gap-1">
          <span className="text-xs text-muted-foreground">起号:</span>
          {[1, 3, 7, 15, 30, 60, 90].map(days => (
            <Button
              key={days}
              size="sm"
              variant={createdDays === days ? "default" : "outline"}
              className="h-7 px-2 text-xs"
              onClick={() => setCreatedDays(createdDays === days ? null : days)}
            >
              {days}日
            </Button>
          ))}
        </div>

        {/* 粉丝范围 */}
        <div className="flex items-center gap-1">
          <span className="text-xs text-muted-foreground">粉丝:</span>
          {[
            { label: '<1k', value: '<1000' },
            { label: '1-3k', value: '1000-3000' },
            { label: '3-5k', value: '3000-5000' },
            { label: '5k-1w', value: '5000-10000' },
            { label: '>1w', value: '>10000' }
          ].map(range => (
            <Button
              key={range.value}
              size="sm"
              variant={followerRange === range.value ? "default" : "outline"}
              className="h-7 px-2 text-xs"
              onClick={() => setFollowerRange(followerRange === range.value ? null : range.value)}
            >
              {range.label}
            </Button>
          ))}
        </div>

        {/* 地区搜索 */}
        <Input
          placeholder="地区"
          value={locationSearch}
          onChange={(e) => setLocationSearch(e.target.value)}
          className="h-7 w-24 text-xs"
        />

        {/* 博主搜索 */}
        <Input
          placeholder="博主"
          value={authorSearch}
          onChange={(e) => setAuthorSearch(e.target.value)}
          className="h-7 w-24 text-xs"
        />

        {/* 监控状态 */}
        <div className="flex items-center gap-1">
          <Button
            size="sm"
            variant={monitoringFilter === true ? "default" : "outline"}
            className="h-7 px-2 text-xs"
            onClick={() => setMonitoringFilter(monitoringFilter === true ? null : true)}
          >
            监控中
          </Button>
          <Button
            size="sm"
            variant={monitoringFilter === false ? "default" : "outline"}
            className="h-7 px-2 text-xs"
            onClick={() => setMonitoringFilter(monitoringFilter === false ? null : false)}
          >
            未监控
          </Button>
        </div>
      </div>

      {/* 表格 */}
      {isLoading ? (
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-8 w-8 animate-spin text-primary" />
        </div>
      ) : filteredAndSortedAuthors.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-20 text-muted-foreground">
          <p className="text-lg mb-2">暂无博主数据</p>
          <p className="text-sm">点击右上角"添加博主"开始监控</p>
        </div>
      ) : (
        <div className="border rounded-lg overflow-hidden">
          <table className="w-full">
            <thead className="bg-muted/50">
              <tr className="text-sm text-muted-foreground">
                <th className="text-left p-3 font-medium w-12">
                  <input
                    type="checkbox"
                    checked={selectedIds.size === filteredAndSortedAuthors.length && filteredAndSortedAuthors.length > 0}
                    onChange={(e) => {
                      if (e.target.checked) {
                        setSelectedIds(new Set(filteredAndSortedAuthors.map((a: any) => a.id)))
                      } else {
                        setSelectedIds(new Set())
                      }
                    }}
                    className="w-4 h-4 cursor-pointer"
                  />
                </th>
                <th className="text-left p-3 font-medium cursor-pointer hover:text-foreground whitespace-nowrap" onClick={() => handleSort("nickname")}>
                  达人 {sortField === "nickname" && (sortOrder === "asc" ? "↑" : "↓")}
                </th>
                <th className="text-left p-3 font-medium cursor-pointer hover:text-foreground whitespace-nowrap" onClick={() => handleSort("aweme_count")}>
                  作品 {sortField === "aweme_count" && (sortOrder === "asc" ? "↑" : "↓")}
                </th>
                <th className="text-left p-3 font-medium cursor-pointer hover:text-foreground whitespace-nowrap" onClick={() => handleSort("publish_freq")}>
                  频率 {sortField === "publish_freq" && (sortOrder === "asc" ? "↑" : "↓")}
                </th>
                <th className="text-left p-3 font-medium cursor-pointer hover:text-foreground whitespace-nowrap" onClick={() => handleSort("follower_count")}>
                  粉丝 {sortField === "follower_count" && (sortOrder === "asc" ? "↑" : "↓")}
                </th>
                <th className="text-left p-3 font-medium cursor-pointer hover:text-foreground whitespace-nowrap" onClick={() => handleSort("yesterday_growth")}>
                  昨日增粉 {sortField === "yesterday_growth" && (sortOrder === "asc" ? "↑" : "↓")}
                </th>
                <th className="text-left p-3 font-medium cursor-pointer hover:text-foreground whitespace-nowrap" onClick={() => handleSort("total_favorited")}>
                  获赞 {sortField === "total_favorited" && (sortOrder === "asc" ? "↑" : "↓")}
                </th>
                <th className="text-left p-3 font-medium cursor-pointer hover:text-foreground whitespace-nowrap" onClick={() => handleSort("like_ratio")}>
                  赞粉比 {sortField === "like_ratio" && (sortOrder === "asc" ? "↑" : "↓")}
                </th>
                <th className="text-left p-3 font-medium cursor-pointer hover:text-foreground whitespace-nowrap" onClick={() => handleSort("avg_intention_count")}>
                  平均意向 {sortField === "avg_intention_count" && (sortOrder === "asc" ? "↑" : "↓")}
                </th>
                <th className="text-left p-3 font-medium cursor-pointer hover:text-foreground whitespace-nowrap" onClick={() => handleSort("intention_work_rate")}>
                  意向率 {sortField === "intention_work_rate" && (sortOrder === "asc" ? "↑" : "↓")}
                </th>
                <th className="text-left p-3 font-medium cursor-pointer hover:text-foreground whitespace-nowrap" onClick={() => handleSort("created_at")}>
                  起号时间 {sortField === "created_at" && (sortOrder === "asc" ? "↑" : "↓")}
                </th>
                <th className="text-right p-3 font-medium">操作</th>
              </tr>
            </thead>
            <tbody>
              {filteredAndSortedAuthors.map((author: any) => (
                <tr
                  key={author.id}
                  className="border-t hover:bg-muted/30 transition-colors cursor-pointer"
                  onClick={() => navigate(`/authors/${author.id}`)}
                >
                  <td className="p-3" onClick={(e) => e.stopPropagation()}>
                    <input
                      type="checkbox"
                      checked={selectedIds.has(author.id)}
                      onChange={() => toggleSelection(author.id)}
                      className="w-4 h-4 cursor-pointer"
                    />
                  </td>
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
                          <span className="font-medium">
                            {author.nickname || "Unknown"}
                          </span>
                          {author.enterprise_verify_reason && (
                            <Badge variant="default" className="text-xs bg-blue-500">
                              ✓ 商家
                            </Badge>
                          )}
                          {author.groups?.map((g: string) => (
                            <Badge key={g} variant="outline" className="text-xs">
                              {g}
                            </Badge>
                          ))}
                        </div>
                        <p className="text-xs text-muted-foreground">
                          {author.unique_id ? `@${author.unique_id}` : author.sec_uid?.slice(0, 15)}
                        </p>
                        {author.signature && (
                          <p className="text-xs text-muted-foreground mt-1 leading-relaxed">
                            {author.signature}
                          </p>
                        )}
                        {author.ip_location && (
                          <p className="text-xs text-muted-foreground mt-1">📍 {author.ip_location}</p>
                        )}
                      </div>
                    </div>
                  </td>
                  <td className="p-3">
                    <span className="font-medium">{author.aweme_count || 0}</span>
                  </td>
                  <td className="p-3">
                    <span className="text-sm">
                      {author.publish_frequency ? `月更${author.publish_frequency}条` : '-'}
                    </span>
                  </td>
                  <td className="p-3">
                    <p className="font-medium">{formatCount(author.follower_count)}</p>
                  </td>
                  <td className="p-3">
                    <div className="flex items-center gap-1">
                      <span className="font-medium">{author.yesterday_growth != null ? author.yesterday_growth : '-'}</span>
                      {author.growth_trend > 0 && <TrendingUp className="h-3 w-3 text-green-500" />}
                      {author.growth_trend < 0 && <TrendingDown className="h-3 w-3 text-red-500" />}
                    </div>
                  </td>
                  <td className="p-3">
                    <span className="font-medium">{author.total_favorited > 0 ? formatCount(author.total_favorited) : '-'}</span>
                  </td>
                  <td className="p-3">
                    <span className="font-medium">
                      {author.follower_count > 0 && author.total_favorited > 0
                        ? (author.total_favorited / author.follower_count).toFixed(1)
                        : "-"}
                    </span>
                  </td>
                  <td className="p-3">
                    <span className="font-medium text-primary">
                      {author.avg_intention_count > 0 ? author.avg_intention_count.toFixed(1) : '-'}
                    </span>
                  </td>
                  <td className="p-3">
                    <span className="font-medium text-orange-500">
                      {author.intention_work_rate > 0 ? `${author.intention_work_rate.toFixed(1)}%` : '-'}
                    </span>
                  </td>
                  <td className="p-3">
                    <span className="text-xs text-muted-foreground">
                      {author.first_publish_at ? new Date(author.first_publish_at).toLocaleDateString('zh-CN') : '-'}
                    </span>
                  </td>
                  <td className="p-3" onClick={(e) => e.stopPropagation()}>
                    <div className="flex items-center justify-end gap-1">
                      {/* Sync dropdown */}
                      <AuthorSyncMenu authorId={author.id} onSync={triggerAuthorSync} />
                      <ContentCreationDialog
                        authorId={author.id}
                        authorName={author.nickname || "Unknown"}
                        trigger={
                          <button className="h-7 w-7 flex items-center justify-center hover:bg-muted rounded transition-colors" title="创作">
                            ✨
                          </button>
                        }
                      />
                      <GroupManagementDialog
                        authorId={author.id}
                        authorName={author.nickname || "Unknown"}
                        trigger={
                          <button className="h-7 w-7 flex items-center justify-center hover:bg-muted rounded transition-colors" title="分组">
                            <Users className="h-3 w-3" />
                          </button>
                        }
                      />
                      <button
                        className="h-7 w-7 flex items-center justify-center hover:bg-muted rounded transition-colors"
                        onClick={() => toggleMonitoring(author.id, author.is_monitoring)}
                        title={author.is_monitoring ? "取消监控" : "开启监控"}
                      >
                        {author.is_monitoring ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
                      </button>
                      <button
                        className="h-7 w-7 flex items-center justify-center hover:bg-muted rounded transition-colors text-red-500 hover:text-red-600"
                        onClick={async () => {
                          if (confirm(`确定要删除博主 "${author.nickname}"？`)) {
                            try {
                              await authorsApi.delete(author.id)
                              queryClient.invalidateQueries({ queryKey: ["authors"] })
                              toast.success("已删除博主")
                            } catch (error: any) {
                              toast.error(error.message || "删除失败")
                            }
                          }
                        }}
                        title="删除"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* 无限滚动 */}
      {filteredAndSortedAuthors.length > 0 && (
        <div ref={sentinelRef} className="flex items-center justify-center py-4">
          {isFetchingNextPage && (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              加载中...
            </div>
          )}
          {!hasNextPage && (
            <span className="text-xs text-muted-foreground/60">
              - 已加载全部 {total} 个博主 -
            </span>
          )}
        </div>
      )}

      {/* 对比选择面板 */}
      {selectedIds.size > 0 && (
        <div className="fixed bottom-6 right-6 bg-background border rounded-lg shadow-lg p-4 w-80 z-50">
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-medium">
              已选择 {selectedIds.size} 个博主
            </h3>
            <Button
              size="sm"
              variant="ghost"
              className="h-6 w-6 p-0"
              onClick={() => setSelectedIds(new Set())}
            >
              <X className="h-4 w-4" />
            </Button>
          </div>
          <div className="space-y-2 max-h-60 overflow-y-auto mb-3">
            {Array.from(selectedIds).map(id => {
              const author = authors.find((a: any) => a.id === id)
              if (!author) return null
              return (
                <div key={id} className="flex items-center gap-2 p-2 bg-muted/30 rounded">
                  <img
                    src={author.avatar_url || ''}
                    alt={author.nickname}
                    className="w-8 h-8 rounded-full object-cover"
                    onError={(e) => {
                      e.currentTarget.src = 'data:image/svg+xml,%3Csvg xmlns="http://www.w3.org/2000/svg" width="32" height="32"%3E%3Crect fill="%23ddd" width="32" height="32"/%3E%3C/svg%3E'
                    }}
                  />
                  <span className="flex-1 text-sm truncate">{author.nickname}</span>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="h-6 w-6 p-0 text-red-500 hover:text-red-600"
                    onClick={() => toggleSelection(id)}
                  >
                    <X className="h-3 w-3" />
                  </Button>
                </div>
              )
            })}
          </div>
          <div className="flex gap-2">
            <Button
              className="flex-1"
              onClick={() => navigate(`/authors/compare?ids=${Array.from(selectedIds).join(",")}`)}
              disabled={selectedIds.size < 2}
            >
              去PK
            </Button>
            <Button
              className="flex-1"
              variant="destructive"
              onClick={handleBatchDelete}
            >
              批量删除
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}
