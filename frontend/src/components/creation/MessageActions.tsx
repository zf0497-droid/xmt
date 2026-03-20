import { useState } from "react"
import { Copy, Check, RefreshCw, Trash2, BookmarkPlus } from "lucide-react"

interface MessageActionsProps {
  content: string
  messageId: number
  sessionId: number
  tokenCount?: number
  metadata?: any
  onRegenerate?: () => void
  onDelete?: (messageId: number) => void
  onToLibrary?: (messageId: number) => void
}

export default function MessageActions({
  content,
  messageId,
  tokenCount,
  metadata,
  onRegenerate,
  onDelete,
  onToLibrary,
}: MessageActionsProps) {
  const [copied, setCopied] = useState(false)

  const charCount = content.replace(/\s/g, "").length
  const tokens = tokenCount ?? metadata?.token_count

  const handleCopy = async () => {
    await navigator.clipboard.writeText(content)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  const handleDelete = () => {
    if (confirm("确定删除这条消息？")) onDelete?.(messageId)
  }

  const btnClass =
    "p-1 rounded hover:bg-accent/50 transition-colors text-muted-foreground hover:text-foreground"
  const iconClass = "h-3.5 w-3.5"

  return (
    <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
      <button className={btnClass} title="复制" onClick={handleCopy}>
        {copied ? <Check className={iconClass} /> : <Copy className={iconClass} />}
      </button>
      <button className={btnClass} title="重新生成" onClick={onRegenerate}>
        <RefreshCw className={iconClass} />
      </button>
      <button className={btnClass} title="删除" onClick={handleDelete}>
        <Trash2 className={iconClass} />
      </button>
      <button className={btnClass} title="加入文案库" onClick={() => onToLibrary?.(messageId)}>
        <BookmarkPlus className={iconClass} />
      </button>
      <span className="text-[10px] text-muted-foreground ml-1">
        {charCount}字{tokens != null && <> · {tokens} tokens</>}
      </span>
    </div>
  )
}
