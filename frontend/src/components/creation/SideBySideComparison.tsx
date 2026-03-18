import { ArrowRight } from "lucide-react"

interface SideBySideComparisonProps {
  original: string
  rewritten: string
  originalTitle?: string
  rewrittenTitle?: string
  className?: string
}

export function SideBySideComparison({
  original,
  rewritten,
  originalTitle = "原文",
  rewrittenTitle = "改写",
  className = "",
}: SideBySideComparisonProps) {
  if (!original && !rewritten) return null

  return (
    <div className={`grid grid-cols-2 gap-3 ${className}`}>
      <div className="space-y-1.5">
        <div className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
          <span className="w-1.5 h-1.5 rounded-full bg-blue-400" />
          {originalTitle}
          <span className="ml-auto text-[10px]">{original.length} 字</span>
        </div>
        <div className="rounded-lg border bg-card/30 p-3 text-sm leading-relaxed whitespace-pre-wrap max-h-[400px] overflow-y-auto">
          {original || "暂无内容"}
        </div>
      </div>

      <div className="space-y-1.5">
        <div className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
          <span className="w-1.5 h-1.5 rounded-full bg-green-400" />
          {rewrittenTitle}
          <span className="ml-auto text-[10px]">{rewritten.length} 字</span>
        </div>
        <div className="rounded-lg border bg-card/30 p-3 text-sm leading-relaxed whitespace-pre-wrap max-h-[400px] overflow-y-auto">
          {rewritten || "暂无内容"}
        </div>
      </div>
    </div>
  )
}
