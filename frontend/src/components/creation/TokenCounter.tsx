import { Hash } from "lucide-react"

interface TokenCounterProps {
  charCount: number
  tokenEstimate: number
  className?: string
}

export function TokenCounter({ charCount, tokenEstimate, className = "" }: TokenCounterProps) {
  return (
    <div className={`flex items-center gap-3 text-xs text-muted-foreground ${className}`}>
      <span className="flex items-center gap-1">
        <Hash className="h-3 w-3" />
        {charCount} 字
      </span>
      <span className="text-muted-foreground/50">|</span>
      <span>~{tokenEstimate} tokens</span>
    </div>
  )
}
