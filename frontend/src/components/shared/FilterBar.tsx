/**
 * FilterBar — Unified filter component aligned with DemandProfile scoring dimensions.
 *
 * Provides:
 *   - Search input
 *   - Sort dropdown (configurable options)
 *   - Score range quick pills (90+, 70-90, 50-70, all)
 *   - Quick-tag pills (dynamically generated from config)
 *   - Result count + reset
 */

import { Search, SlidersHorizontal, X, RotateCcw } from "lucide-react"
import { Input } from "@/components/ui/input"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"

// ── Types ──

export interface SortOption {
  value: string
  label: string
}

export interface ScoreRange {
  label: string
  min: number
  max: number
}

export interface QuickTag {
  value: string
  label: string
  color?: string // tailwind color class, e.g. "text-amber-400 border-amber-500/30"
}

export interface FilterBarConfig {
  /** Placeholder text for search input */
  searchPlaceholder?: string
  /** Available sort options */
  sortOptions?: SortOption[]
  /** Score-range presets */
  scoreRanges?: ScoreRange[]
  /** Quick filter tags */
  quickTags?: QuickTag[]
  /** Show score range pills */
  showScoreRange?: boolean
  /** Label for score dimension */
  scoreDimensionLabel?: string
}

export interface FilterBarState {
  search: string
  sortBy: string
  scoreMin: number
  scoreMax: number
  activeTags: string[]
}

interface FilterBarProps {
  config: FilterBarConfig
  state: FilterBarState
  onChange: (state: Partial<FilterBarState>) => void
  totalCount?: number
  filteredCount?: number
  className?: string
  /** Compact mode — less spacing, for embedding in side panels */
  compact?: boolean
}

// ── Default score ranges ──

const DEFAULT_SCORE_RANGES: ScoreRange[] = [
  { label: "全部", min: 0, max: 100 },
  { label: "90+ 精选", min: 90, max: 100 },
  { label: "70-90 优质", min: 70, max: 89 },
  { label: "50-70 观察", min: 50, max: 69 },
]

// ── Component ──

export function FilterBar({
  config,
  state,
  onChange,
  totalCount,
  filteredCount,
  className,
  compact = false,
}: FilterBarProps) {
  const {
    searchPlaceholder = "搜索...",
    sortOptions = [],
    scoreRanges = DEFAULT_SCORE_RANGES,
    quickTags = [],
    showScoreRange = true,
    scoreDimensionLabel = "综合分",
  } = config

  const hasActiveFilters =
    state.search.trim() !== "" ||
    state.scoreMin > 0 ||
    state.scoreMax < 100 ||
    state.activeTags.length > 0

  const handleReset = () => {
    onChange({
      search: "",
      scoreMin: 0,
      scoreMax: 100,
      activeTags: [],
      sortBy: sortOptions[0]?.value || "",
    })
  }

  const toggleTag = (tag: string) => {
    const next = state.activeTags.includes(tag)
      ? state.activeTags.filter((t) => t !== tag)
      : [...state.activeTags, tag]
    onChange({ activeTags: next })
  }

  const isScoreRangeActive = (range: ScoreRange) =>
    state.scoreMin === range.min && state.scoreMax === range.max

  return (
    <div className={cn("space-y-3", className)}>
      {/* Row 1: Search + Sort */}
      <div className={cn("flex items-center gap-3", compact && "gap-2")}>
        <div className="relative flex-1">
          <Search className={cn(
            "absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground",
            compact ? "h-3.5 w-3.5" : "h-4 w-4"
          )} />
          <Input
            className={cn(
              "pl-9 text-sm",
              compact ? "h-8" : "h-9"
            )}
            placeholder={searchPlaceholder}
            value={state.search}
            onChange={(e) => onChange({ search: e.target.value })}
          />
          {state.search && (
            <button
              className="absolute right-2.5 top-1/2 -translate-y-1/2"
              onClick={() => onChange({ search: "" })}
            >
              <X className="h-3.5 w-3.5 text-muted-foreground hover:text-foreground" />
            </button>
          )}
        </div>

        {sortOptions.length > 0 && (
          <select
            className={cn(
              "filter-control shrink-0",
              compact ? "h-8 text-xs" : "h-9 text-sm"
            )}
            value={state.sortBy}
            onChange={(e) => onChange({ sortBy: e.target.value })}
          >
            {sortOptions.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        )}
      </div>

      {/* Row 2: Score Range Pills */}
      {showScoreRange && scoreRanges.length > 0 && (
        <div className="flex items-center gap-2 flex-wrap">
          <span className={cn(
            "text-muted-foreground flex items-center gap-1 shrink-0",
            compact ? "text-xs" : "text-sm"
          )}>
            <SlidersHorizontal className={compact ? "h-3 w-3" : "h-3.5 w-3.5"} />
            {scoreDimensionLabel}
          </span>
          {scoreRanges.map((range) => (
            <button
              key={`${range.min}-${range.max}`}
              className={cn(
                "filter-pill",
                compact ? "text-xs px-2.5 py-1" : "text-sm px-3 py-1.5"
              )}
              data-active={isScoreRangeActive(range) ? "true" : undefined}
              onClick={() => onChange({ scoreMin: range.min, scoreMax: range.max })}
            >
              {range.label}
            </button>
          ))}
        </div>
      )}

      {/* Row 3: Quick Tags */}
      {quickTags.length > 0 && (
        <div className="flex items-center gap-2 flex-wrap">
          {quickTags.map((tag) => (
            <button
              key={tag.value}
              className={cn(
                "inline-flex items-center rounded-md border transition-colors",
                compact ? "text-xs px-2 py-0.5" : "text-sm px-2.5 py-1",
                state.activeTags.includes(tag.value)
                  ? "bg-primary/10 text-primary border-primary/30 font-medium"
                  : cn(
                      "border-border text-muted-foreground hover:text-foreground hover:border-muted-foreground/50",
                      tag.color
                    )
              )}
              onClick={() => toggleTag(tag.value)}
            >
              {tag.label}
            </button>
          ))}
        </div>
      )}

      {/* Row 4: Stats + Reset */}
      {(totalCount !== undefined || hasActiveFilters) && (
        <div className={cn(
          "flex items-center gap-3",
          compact ? "text-xs" : "text-sm"
        )}>
          {totalCount !== undefined && (
            <span className="text-muted-foreground">
              共 <span className="text-foreground font-medium">{totalCount}</span> 条
              {filteredCount !== undefined && filteredCount !== totalCount && (
                <span className="ml-1">
                  (筛选 <span className="text-foreground font-medium">{filteredCount}</span> 条)
                </span>
              )}
            </span>
          )}
          {hasActiveFilters && (
            <button
              className="text-destructive hover:underline flex items-center gap-1 ml-auto"
              onClick={handleReset}
            >
              <RotateCcw className="h-3 w-3" />
              重置筛选
            </button>
          )}
        </div>
      )}
    </div>
  )
}
