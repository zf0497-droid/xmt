import { useEffect, useRef } from "react"
import { cn } from "@/lib/utils"

interface AutoResizeTextareaProps {
  value: string
  onChange: (value: string) => void
  placeholder?: string
  minHeight?: number
  maxHeight?: number
  className?: string
}

export function AutoResizeTextarea({
  value,
  onChange,
  placeholder,
  minHeight = 80,
  maxHeight = 400,
  className,
}: AutoResizeTextareaProps) {
  const ref = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = "auto"
    el.style.height = `${Math.min(Math.max(el.scrollHeight, minHeight), maxHeight)}px`
  }, [value, minHeight, maxHeight])

  return (
    <textarea
      ref={ref}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      style={{ minHeight, maxHeight }}
      className={cn(
        "w-full px-3 py-2 rounded-md border bg-card text-sm resize-none focus:outline-none focus:ring-1 focus:ring-primary leading-relaxed overflow-y-auto",
        className,
      )}
    />
  )
}
