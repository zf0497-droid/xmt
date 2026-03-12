/**
 * ScoreBadge — Unified score display component.
 *
 * Supports:
 *   - Inline pill (default)
 *   - Progress bar variant
 *   - Color-coded by score tier
 */

import { cn } from "@/lib/utils"

interface ScoreBadgeProps {
  /** Score value 0-100 */
  score: number
  /** Label displayed before or inside the badge */
  label?: string
  /** Display variant */
  variant?: "pill" | "bar" | "mini"
  /** Additional class names */
  className?: string
}

function getScoreColor(score: number): {
  text: string
  bg: string
  bar: string
  border: string
} {
  if (score >= 90) return { text: "text-rose-400", bg: "bg-rose-500/10", bar: "bg-rose-500", border: "border-rose-500/30" }
  if (score >= 70) return { text: "text-amber-400", bg: "bg-amber-500/10", bar: "bg-amber-500", border: "border-amber-500/30" }
  if (score >= 50) return { text: "text-blue-400", bg: "bg-blue-500/10", bar: "bg-blue-500", border: "border-blue-500/30" }
  return { text: "text-muted-foreground", bg: "bg-muted", bar: "bg-muted-foreground", border: "border-border" }
}

function getScoreTier(score: number): string {
  if (score >= 90) return "精选"
  if (score >= 70) return "优质"
  if (score >= 50) return "潜力"
  return "普通"
}

export function ScoreBadge({ score, label, variant = "pill", className }: ScoreBadgeProps) {
  const colors = getScoreColor(score)
  const rounded = Math.round(score)

  if (variant === "mini") {
    return (
      <span className={cn(
        "inline-flex items-center gap-1 text-xs font-medium",
        colors.text,
        className
      )}>
        {label && <span className="text-muted-foreground font-normal">{label}</span>}
        {rounded}
      </span>
    )
  }

  if (variant === "bar") {
    return (
      <div className={cn("space-y-1", className)}>
        <div className="flex items-center justify-between text-xs">
          <span className="text-muted-foreground">{label || "评分"}</span>
          <span className={cn("font-semibold", colors.text)}>{rounded}</span>
        </div>
        <div className="w-full h-1.5 bg-muted rounded-full overflow-hidden">
          <div
            className={cn("h-full rounded-full transition-all duration-500", colors.bar)}
            style={{ width: `${Math.min(100, rounded)}%` }}
          />
        </div>
      </div>
    )
  }

  // Default: pill
  return (
    <span className={cn(
      "inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-md border",
      colors.bg,
      colors.text,
      colors.border,
      className
    )}>
      {label && <span className="text-muted-foreground font-normal">{label}</span>}
      <span className="font-bold">{rounded}</span>
      <span className="text-[10px] opacity-70">{getScoreTier(rounded)}</span>
    </span>
  )
}

/** Multi-dimension score display (e.g. showing 4 sub-scores) */
export function ScoreBreakdown({
  scores,
  className,
}: {
  scores: { label: string; value: number }[]
  className?: string
}) {
  return (
    <div className={cn("grid gap-2", className)} style={{ gridTemplateColumns: `repeat(${Math.min(scores.length, 4)}, 1fr)` }}>
      {scores.map((s) => {
        const colors = getScoreColor(s.value)
        return (
          <div key={s.label} className={cn("text-center rounded-lg py-1.5 px-1 border", colors.bg, colors.border)}>
            <p className={cn("text-base font-bold", colors.text)}>{Math.round(s.value)}</p>
            <p className="text-[10px] text-muted-foreground mt-0.5">{s.label}</p>
          </div>
        )
      })}
    </div>
  )
}
