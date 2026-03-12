import { useState } from "react"
import { ArrowUpDown, ArrowUp, ArrowDown, Filter, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { cn } from "@/lib/utils"

export type SortField =
  | "intent_count"
  | "intent_rate"
  | "engagement"
  | "digg_count"
  | "comment_count"
  | "collect_count"
  | "share_count"
  | "publish_time"

export type SortOrder = "asc" | "desc"

export interface VideoFilters {
  timeRange?: string
  followerRange?: string
  durationRange?: string
  location?: string
}

interface VideoFilterBarProps {
  sortField: SortField
  sortOrder: SortOrder
  filters: VideoFilters
  onSortChange: (field: SortField, order: SortOrder) => void
  onFiltersChange: (filters: VideoFilters) => void
  totalCount?: number
  filteredCount?: number
  isStreaming?: boolean
  hasActiveFilters?: boolean
  className?: string
}

const SORT_OPTIONS: { value: SortField; label: string }[] = [
  { value: "intent_count", label: "意向数" },
  { value: "intent_rate", label: "意向率" },
  { value: "engagement", label: "综合" },
  { value: "digg_count", label: "点赞" },
  { value: "comment_count", label: "评论" },
  { value: "collect_count", label: "收藏" },
  { value: "share_count", label: "转发" },
  { value: "publish_time", label: "发布时间" },
]

const TIME_RANGES = [
  { value: "24h", label: "24小时" },
  { value: "3d", label: "3日" },
  { value: "7d", label: "7日" },
  { value: "15d", label: "15日" },
  { value: "30d", label: "30日" },
  { value: "60d", label: "60日" },
  { value: "90d", label: "90日" },
]

const FOLLOWER_RANGES = [
  { value: "<1k", label: "<1000" },
  { value: "1k-3k", label: "1000-3000" },
  { value: "3k-5k", label: "3000-5000" },
  { value: "5k-10k", label: "5000-1W" },
  { value: ">10k", label: ">1W" },
]

const DURATION_RANGES = [
  { value: "<15", label: "<15秒" },
  { value: "15-30", label: "15-30秒" },
  { value: "30-60", label: "30-60秒" },
  { value: ">60", label: ">60秒" },
]

export function VideoFilterBar({
  sortField,
  sortOrder,
  filters,
  onSortChange,
  onFiltersChange,
  totalCount = 0,
  filteredCount = 0,
  isStreaming = false,
  hasActiveFilters = false,
  className,
}: VideoFilterBarProps) {
  const [locationInput, setLocationInput] = useState(filters.location || "")

  const handleSortClick = (field: SortField) => {
    if (field === sortField) {
      onSortChange(field, sortOrder === "asc" ? "desc" : "asc")
    } else {
      onSortChange(field, "desc")
    }
  }

  const clearFilter = (key: keyof VideoFilters) => {
    const newFilters = { ...filters }
    delete newFilters[key]
    onFiltersChange(newFilters)
    if (key === "location") setLocationInput("")
  }

  const clearAllFilters = () => {
    onFiltersChange({})
    setLocationInput("")
  }

  const activeFilterCount = Object.keys(filters).filter(k => filters[k as keyof VideoFilters]).length

  return (
    <div className={cn("flex items-center gap-2 flex-wrap", className)}>
      {/* Sort Buttons */}
      <div className="flex items-center gap-1 bg-muted/30 rounded-lg p-1">
        {SORT_OPTIONS.map((option) => {
          const isActive = sortField === option.value
          return (
            <Button
              key={option.value}
              variant="ghost"
              size="sm"
              onClick={() => handleSortClick(option.value)}
              className={cn(
                "h-7 text-xs gap-1",
                isActive && "bg-background shadow-sm"
              )}
            >
              {option.label}
              {isActive && (
                sortOrder === "desc" ?
                  <ArrowDown className="h-3 w-3" /> :
                  <ArrowUp className="h-3 w-3" />
              )}
            </Button>
          )
        })}
      </div>

      {/* Result Count */}
      {totalCount > 0 && (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <span>
            共 <span className="text-foreground font-medium">{totalCount}</span> 条
            {isStreaming && <span className="text-primary ml-1 animate-pulse">...</span>}
          </span>
          {hasActiveFilters && filteredCount !== totalCount && (
            <span className="text-xs">
              (筛选后 <span className="text-foreground font-medium">{filteredCount}</span> 条)
            </span>
          )}
        </div>
      )}

      {/* Filter Popover */}
      <Popover>
        <PopoverTrigger asChild>
          <Button variant="outline" size="sm" className="h-7 text-xs gap-1.5">
            <Filter className="h-3 w-3" />
            筛选
            {activeFilterCount > 0 && (
              <Badge variant="secondary" className="h-4 px-1 text-[10px] ml-0.5">
                {activeFilterCount}
              </Badge>
            )}
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-80" align="start">
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h4 className="font-medium text-sm">筛选条件</h4>
              {activeFilterCount > 0 && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={clearAllFilters}
                  className="h-6 text-xs"
                >
                  清空
                </Button>
              )}
            </div>

            {/* Time Range */}
            <div>
              <label className="text-xs text-muted-foreground mb-1.5 block">时间范围</label>
              <div className="flex flex-wrap gap-1.5">
                {TIME_RANGES.map((range) => (
                  <Button
                    key={range.value}
                    variant={filters.timeRange === range.value ? "default" : "outline"}
                    size="sm"
                    onClick={() => onFiltersChange({ ...filters, timeRange: range.value })}
                    className="h-7 text-xs"
                  >
                    {range.label}
                  </Button>
                ))}
              </div>
            </div>

            {/* Follower Range */}
            <div>
              <label className="text-xs text-muted-foreground mb-1.5 block">粉丝数</label>
              <div className="flex flex-wrap gap-1.5">
                {FOLLOWER_RANGES.map((range) => (
                  <Button
                    key={range.value}
                    variant={filters.followerRange === range.value ? "default" : "outline"}
                    size="sm"
                    onClick={() => onFiltersChange({ ...filters, followerRange: range.value })}
                    className="h-7 text-xs"
                  >
                    {range.label}
                  </Button>
                ))}
              </div>
            </div>

            {/* Duration Range */}
            <div>
              <label className="text-xs text-muted-foreground mb-1.5 block">时长</label>
              <div className="flex flex-wrap gap-1.5">
                {DURATION_RANGES.map((range) => (
                  <Button
                    key={range.value}
                    variant={filters.durationRange === range.value ? "default" : "outline"}
                    size="sm"
                    onClick={() => onFiltersChange({ ...filters, durationRange: range.value })}
                    className="h-7 text-xs"
                  >
                    {range.label}
                  </Button>
                ))}
              </div>
            </div>

            {/* Location */}
            <div>
              <label className="text-xs text-muted-foreground mb-1.5 block">地区</label>
              <div className="flex gap-2">
                <Input
                  placeholder="输入地区名称"
                  value={locationInput}
                  onChange={(e) => setLocationInput(e.target.value)}
                  className="h-8 text-xs"
                />
                <Button
                  size="sm"
                  onClick={() => onFiltersChange({ ...filters, location: locationInput })}
                  className="h-8 text-xs"
                >
                  应用
                </Button>
              </div>
            </div>
          </div>
        </PopoverContent>
      </Popover>

      {/* Active Filters */}
      {activeFilterCount > 0 && (
        <div className="flex items-center gap-1.5 flex-wrap">
          {filters.timeRange && (
            <Badge variant="secondary" className="h-6 text-xs gap-1">
              {TIME_RANGES.find(r => r.value === filters.timeRange)?.label}
              <X
                className="h-3 w-3 cursor-pointer hover:text-destructive"
                onClick={() => clearFilter("timeRange")}
              />
            </Badge>
          )}
          {filters.followerRange && (
            <Badge variant="secondary" className="h-6 text-xs gap-1">
              粉丝: {FOLLOWER_RANGES.find(r => r.value === filters.followerRange)?.label}
              <X
                className="h-3 w-3 cursor-pointer hover:text-destructive"
                onClick={() => clearFilter("followerRange")}
              />
            </Badge>
          )}
          {filters.durationRange && (
            <Badge variant="secondary" className="h-6 text-xs gap-1">
              时长: {DURATION_RANGES.find(r => r.value === filters.durationRange)?.label}
              <X
                className="h-3 w-3 cursor-pointer hover:text-destructive"
                onClick={() => clearFilter("durationRange")}
              />
            </Badge>
          )}
          {filters.location && (
            <Badge variant="secondary" className="h-6 text-xs gap-1">
              地区: {filters.location}
              <X
                className="h-3 w-3 cursor-pointer hover:text-destructive"
                onClick={() => clearFilter("location")}
              />
            </Badge>
          )}
        </div>
      )}
    </div>
  )
}
