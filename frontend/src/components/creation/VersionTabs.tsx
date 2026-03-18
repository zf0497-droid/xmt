import { cn } from "@/lib/utils"
import { StreamingTextDisplay } from "./StreamingTextDisplay"

interface Version {
  index: number
  text: string
}

interface VersionTabsProps {
  versions: Version[]
  activeIndex: number
  onSelect: (index: number) => void
  isStreaming: boolean
  streamingIndex: number
  className?: string
}

export function VersionTabs({
  versions,
  activeIndex,
  onSelect,
  isStreaming,
  streamingIndex,
  className = "",
}: VersionTabsProps) {
  if (versions.length === 0) return null

  return (
    <div className={className}>
      {versions.length > 1 && (
        <div className="flex items-center gap-1 mb-3">
          {versions.map((v) => (
            <button
              key={v.index}
              onClick={() => onSelect(v.index)}
              className={cn(
                "px-3 py-1.5 rounded-md text-xs font-medium transition-all",
                activeIndex === v.index
                  ? "bg-primary/10 text-primary"
                  : "text-muted-foreground hover:text-foreground hover:bg-accent"
              )}
            >
              版本 {v.index + 1}
            </button>
          ))}
        </div>
      )}
      <StreamingTextDisplay
        text={versions[activeIndex]?.text ?? ""}
        isStreaming={isStreaming && streamingIndex === activeIndex}
      />
    </div>
  )
}
