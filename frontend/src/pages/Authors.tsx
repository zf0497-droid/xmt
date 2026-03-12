import { useState, useCallback, useMemo } from "react"
import { useInfiniteQuery } from "@tanstack/react-query"
import { Loader2 } from "lucide-react"
import { AuthorCard } from "@/components/authors/AuthorCard"
import { AddAuthorDialog } from "@/components/authors/AddAuthorDialog"
import { AuthorFilterBar, type AuthorSortField, type SortOrder, type AuthorFilters } from "@/components/author/AuthorFilterBar"
import { authorsApi } from "@/lib/api"
import { useInfiniteScroll } from "@/hooks/useInfiniteScroll"
import { applyAuthorFilters, sortAuthors } from "@/lib/authorFilters"

export default function Authors() {
  const [sortField, setSortField] = useState<AuthorSortField>("follower_count")
  const [sortOrder, setSortOrder] = useState<SortOrder>("desc")
  const [filters, setFilters] = useState<AuthorFilters>({})

  const {
    data,
    isLoading,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: ["authors"],
    queryFn: ({ pageParam = 1 }) =>
      authorsApi.list({
        page: pageParam,
        page_size: 20,
      }),
    getNextPageParam: (lastPage: any) =>
      lastPage.page < lastPage.total_pages ? lastPage.page + 1 : undefined,
    initialPageParam: 1,
    refetchInterval: 30000,
  })

  const authors = data?.pages.flatMap((p: any) => p.items) || []
  const total = data?.pages[0]?.total || 0

  const filteredAndSortedAuthors = useMemo(() => {
    const filtered = applyAuthorFilters(authors, filters)
    return sortAuthors(filtered, sortField, sortOrder)
  }, [authors, filters, sortField, sortOrder])

  const hasActiveFilters = Object.keys(filters).some(k => filters[k as keyof AuthorFilters])

  const loadMore = useCallback(() => {
    if (hasNextPage && !isFetchingNextPage) fetchNextPage()
  }, [hasNextPage, isFetchingNextPage, fetchNextPage])

  const sentinelRef = useInfiniteScroll(loadMore, hasNextPage === true && !isFetchingNextPage)

  return (
    <div className="space-y-6">
      {/* Author Filter Bar with Add Button */}
      {authors.length > 0 && (
        <div className="flex items-center gap-3">
          <AuthorFilterBar
            sortField={sortField}
            sortOrder={sortOrder}
            filters={filters}
            onSortChange={(field, order) => {
              setSortField(field)
              setSortOrder(order)
            }}
            onFiltersChange={setFilters}
            totalCount={total}
            filteredCount={filteredAndSortedAuthors.length}
            hasActiveFilters={hasActiveFilters}
            className="flex-1"
          />
          <AddAuthorDialog />
        </div>
      )}

      {/* Grid */}
      {isLoading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 gap-5">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-56 bg-card animate-pulse rounded-xl border" />
          ))}
        </div>
      ) : filteredAndSortedAuthors.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-24 text-muted-foreground">
          <p className="text-lg mb-2">还没有添加博主</p>
          <p className="text-sm">点击右上角的"添加博主"开始监控</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 gap-5">
          {filteredAndSortedAuthors.map((author: any) => (
            <AuthorCard key={author.id} author={author} />
          ))}
        </div>
      )}

      {/* Infinite scroll sentinel */}
      {authors.length > 0 && (
        <div ref={sentinelRef} className="flex items-center justify-center py-6">
          {isFetchingNextPage && (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              加载中...
            </div>
          )}
          {!hasNextPage && (
            <span className="text-sm text-muted-foreground/60">- 已加载全部 {total} 位博主 -</span>
          )}
        </div>
      )}
    </div>
  )
}
