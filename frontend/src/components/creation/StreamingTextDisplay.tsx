import { useEffect, useRef } from "react"
import { Copy, Check } from "lucide-react"
import { useState } from "react"

interface StreamingTextDisplayProps {
  text: string
  isStreaming: boolean
  className?: string
}

export function StreamingTextDisplay({ text, isStreaming, className = "" }: StreamingTextDisplayProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (isStreaming && containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight
    }
  }, [text, isStreaming])

  const handleCopy = async () => {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  if (!text && !isStreaming) return null

  return (
    <div className={`relative group ${className}`}>
      <div
        ref={containerRef}
        className="rounded-lg border bg-card/50 p-4 max-h-[500px] overflow-y-auto text-sm leading-relaxed whitespace-pre-wrap"
      >
        {text}
        {isStreaming && (
          <span className="inline-block w-0.5 h-4 bg-primary ml-0.5 animate-pulse" />
        )}
      </div>
      {text && !isStreaming && (
        <button
          onClick={handleCopy}
          className="absolute top-2 right-2 p-1.5 rounded-md bg-card/80 border opacity-0 group-hover:opacity-100 transition-opacity hover:bg-accent"
          title="复制"
        >
          {copied ? (
            <Check className="h-3.5 w-3.5 text-green-400" />
          ) : (
            <Copy className="h-3.5 w-3.5 text-muted-foreground" />
          )}
        </button>
      )}
    </div>
  )
}
