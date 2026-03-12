import { useState } from "react"
import { ArrowUpDown, ArrowUp, ArrowDown, Filter, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { cn } from "@/lib/utils"

export type AuthorSortField =
  | "follower_count"
  | "follower_growth_yesterday"
  | "like_follower_ratio"
  | "avg_engagement_rate"
  | "avg_intent_count"
  | "intent_work_rate"
  | "publish_frequency"
  | "aweme_count"
  | "account_age"

export type SortOrder = "asc" | "desc"

export interface AuthorFilters {
  accountAge?: string
  followerRange?: string
  location?: string
  monitoringStatus?: string
}

interface AuthorFilterBarProps {
  sortField: AuthorSortField
  sortOrder: SortOrder
  filters: AuthorFilters
  onSortChange: (field: AuthorSortField, order: SortOrder) => void
  onFiltersChange: (filters: AuthorFilters) => void
  totalCount?: number
  filteredCount?: number
  hasActiveFilters?: boolean
  className?: string
}

const SORT_OPTIONS: { value: AuthorSortField; label: string }[] = [
  { value: "follower_count", label: "粉丝数" },
  { value: "follower_growth_yesterday", label: "昨日新增" },
  { value: "like_follower_ratio", label: "赞粉比" },
  { value: "avg_engagement_rate", label: "平均互动率" },
  { value: "avg_intent_count", label: "平均意向数" },
  { value: "intent_work_rate", label: "意向作品率" },
  { value: "publish_frequency", label: "发布频率" },
  { value: "aweme_count", label: "作品数" },
  { value: "account_age", label: "起号时间" },
]

const ACCOUNT_AGE_RANGES = [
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

const MONITORING_STATUS = [
  { value: "monitoring", label: "监控中" },
  { value: "not_monitoring", label: "未监控" },
]

export function AuthorFilterBar({
  sortField,
  sortOrder,
  filters,
  onSortChange,
  onFiltersChange,
  totalCount = 0,
  filteredCount = 0,
  hasActiveFilters = false,
  className,
}: AuthorFilterBarProps) {
  const [locationInput, setLocationInput] = useState(filters.location || "")

  const handleSortClick = (field: AuthorSortField) => {
    if (field === sortField) {
      onSortChange(field, sortOrder === "asc" ? "desc" : "asc")
    } else {
      onSortChange(field, "desc")
    }
  }

  const clearFilter = (key: keyof AuthorFilters) => {
    const newFilters = { ...filters }
    delete newFilters[key]
    onFiltersChange(newFilters)
    if (key === "location") setLocationInput("")
  }

  const clearAllFilters = () => {
    onFiltersChange({})
    setLocationInput("")
  }

  const activeFilterCount = Object.keys(filters).filter(k => filters[k as keyof AuthorFilters]).length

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
            共 <span className="text-foreground font-medium">{totalCount}</span> 个
          </span>
          {hasActiveFilters && filteredCount !== totalCount && (
            <span className="text-xs">
              (筛选后 <span className="text-foreground font-medium">{filteredCount}</span> 个)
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

            {/* Account Age */}
            <div>
              <label className="text-xs text-muted-foreground mb-1.5 block">起号时间</label>
              <div className="flex flex-wrap gap-1.5">
                {ACCOUNT_AGE_RANGES.map((range) => (
                  <Button
                    key={range.value}
                    variant={filters.accountAge === range.value ? "default" : "outline"}
                    size="sm"
                    onClick={() => onFiltersChange({ ...filters, accountAge: range.value })}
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

            {/* Monitoring Status */}
            <div>
              <label className="text-xs text-muted-foreground mb-1.5 block">监控状态</label>
              <div className="flex flex-wrap gap-1.5">
                {MONITORING_STATUS.map((status) => (
                  <Button
                    key={status.value}
                    variant={filters.monitoringStatus === status.value ? "default" : "outline"}
                    size="sm"
                    onClick={() => onFiltersChange({ ...filters, monitoringStatus: status.value })}
                    className="h-7 text-xs"
                  >
                    {status.label}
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
          {filters.accountAge && (
            <Badge variant="secondary" className="h-6 text-xs gap-1">
              {ACCOUNT_AGE_RANGES.find(r => r.value === filters.accountAge)?.label}
              <X
                className="h-3 w-3 cursor-pointer hover:text-destructive"
                onClick={() => clearFilter("accountAge")}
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
          {filters.monitoringStatus && (
            <Badge variant="secondary" className="h-6 text-xs gap-1">
              {MONITORING_STATUS.find(s => s.value === filters.monitoringStatus)?.label}
              <X
                className="h-3 w-3 cursor-pointer hover:text-destructive"
                onClick={() => clearFilter("monitoringStatus")}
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
