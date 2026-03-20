import { useState, useRef, useEffect } from "react"
import { cn } from "@/lib/utils"
import { Copy, Check, RefreshCw, Trash2, BookmarkPlus, FileText, ChevronDown, ChevronUp, Pencil, RotateCcw, AlertCircle, Bug } from "lucide-react"

export interface ChatMessageData {
  id?: number
  role: "user" | "assistant"
  content: string
  attachments?: { type: string; data: string; media_type?: string }[]
  status?: "sending" | "failed"
  _retryParams?: { text: string; sourceText?: string; attachments?: any[]; isGenerate: boolean; generateConfig?: { wordCount?: number; versionCount?: number; templateId?: number | null } }
  token_count?: number
  created_at?: string
  metadata?: {
    type?: "chat" | "generate" | "source_text"
    generate_group_id?: string
    version_index?: number
    version_total?: number
    word_count?: number
    token_count?: number
    duration_ms?: number
    platform?: string
    model_name?: string
    compare_group_id?: string
    template_id?: number
    version_count?: number
    debug_context?: any
    debug_request?: any
    debug_response?: any
  }
}

interface ChatMessageProps {
  message: ChatMessageData
  isStreaming?: boolean
  sessionId?: number
  fullWidth?: boolean
  onRegenerate?: () => void
  onDelete?: (messageId: number) => void
  onToLibrary?: (messageId: number) => void
  onEditMessage?: (messageId: number, newContent: string) => void
  onReExtract?: (messageId: number) => void
  onRetry?: (message: ChatMessageData) => void
}

function imgSrc(att: { data: string; media_type?: string }) {
  if (att.data.startsWith("data:")) return att.data
  return `data:${att.media_type || "image/png"};base64,${att.data}`
}

function formatTime(dateStr?: string) {
  if (!dateStr) return ""
  // 后端返回UTC时间但无"Z"后缀，强制补"Z"确保解析为UTC再转本地时间
  const normalized = dateStr.endsWith("Z") || dateStr.includes("+") ? dateStr : dateStr + "Z"
  const d = new Date(normalized)
  if (isNaN(d.getTime())) return ""
  const now = new Date()
  const isToday = d.toDateString() === now.toDateString()
  const hh = String(d.getHours()).padStart(2, "0")
  const mm = String(d.getMinutes()).padStart(2, "0")
  if (isToday) return `${hh}:${mm}`
  return `${d.getMonth() + 1}/${d.getDate()} ${hh}:${mm}`
}

export function ChatMessage({ message, isStreaming, sessionId, fullWidth, onRegenerate, onDelete, onToLibrary, onEditMessage, onReExtract, onRetry }: ChatMessageProps) {
  const [copied, setCopied] = useState(false)
  const [sourceExpanded, setSourceExpanded] = useState(true)
  const [editing, setEditing] = useState(false)
  const [debugExpanded, setDebugExpanded] = useState(false)
  const editRef = useRef<HTMLElement>(null)
  const isUser = message.role === "user"
  const isSourceText = message.metadata?.type === "source_text"
  const images = message.attachments?.filter((a) => a.type === "image") ?? []

  const wordCount = message.content.replace(/\s/g, "").length
  const tokenCount = message.metadata?.token_count || message.token_count || 0
  const timeStr = formatTime(message.created_at)

  const handleCopy = async () => {
    await navigator.clipboard.writeText(message.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  const handleDelete = () => {
    if (!message.id || !onDelete) return
    if (confirm("确定删除这条消息？")) {
      onDelete(message.id)
    }
  }

  const startEdit = () => {
    setEditing(true)
  }

  useEffect(() => {
    if (editing && editRef.current) {
      const el = editRef.current
      el.focus()
      // 光标移到末尾
      const range = document.createRange()
      const sel = window.getSelection()
      range.selectNodeContents(el)
      range.collapse(false)
      sel?.removeAllRanges()
      sel?.addRange(range)
    }
  }, [editing])

  const confirmEdit = () => {
    const text = (editRef.current?.innerText || "").trim()
    if (text && text !== message.content && message.id && onEditMessage) {
      onEditMessage(message.id, text)
    }
    setEditing(false)
  }

  const cancelEdit = () => {
    setEditing(false)
  }

  // 操作按钮组（复用）
  const ActionButtons = ({ showRegenerate = false }: { showRegenerate?: boolean }) => (
    <div className="flex items-center gap-1 mt-1 opacity-0 group-hover:opacity-100 transition-opacity">
      {onEditMessage && message.id && !isStreaming && (
        <button
          onClick={startEdit}
          className="p-1 rounded hover:bg-accent/50 transition-colors text-muted-foreground hover:text-foreground"
          title="编辑"
        >
          <Pencil className="h-3.5 w-3.5" />
        </button>
      )}
      <button
        onClick={handleCopy}
        className="p-1 rounded hover:bg-accent/50 transition-colors text-muted-foreground hover:text-foreground"
        title="复制"
      >
        {copied ? <Check className="h-3.5 w-3.5 text-green-500" /> : <Copy className="h-3.5 w-3.5" />}
      </button>

      {showRegenerate && onRegenerate && (
        <button
          onClick={onRegenerate}
          className="p-1 rounded hover:bg-accent/50 transition-colors text-muted-foreground hover:text-foreground"
          title="重新生成"
        >
          <RefreshCw className="h-3.5 w-3.5" />
        </button>
      )}

      {onDelete && message.id && (
        <button
          onClick={handleDelete}
          className="p-1 rounded hover:bg-accent/50 transition-colors text-muted-foreground hover:text-destructive"
          title="删除"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      )}

      {onToLibrary && message.id && !isUser && (
        <button
          onClick={() => onToLibrary(message.id!)}
          className="p-1 rounded hover:bg-accent/50 transition-colors text-muted-foreground hover:text-foreground"
          title="加入文案库"
        >
          <BookmarkPlus className="h-3.5 w-3.5" />
        </button>
      )}

      {!isUser && (
        <button
          onClick={() => setDebugExpanded(!debugExpanded)}
          className={cn(
            "p-1 rounded hover:bg-accent/50 transition-colors",
            debugExpanded ? "text-amber-500" : "text-muted-foreground hover:text-foreground"
          )}
          title="DEBUG 信息"
        >
          <Bug className="h-3.5 w-3.5" />
        </button>
      )}

      <span className="text-[10px] text-muted-foreground/60 ml-1">
        {wordCount > 0 && `${wordCount}字`}
        {tokenCount > 0 && ` · ${tokenCount}t`}
        {timeStr && ` · ${timeStr}`}
      </span>
    </div>
  )

  // source_text 类型：特殊渲染
  if (isSourceText) {
    const platform = message.metadata?.platform || ""
    const charCount = message.content.replace(/\s/g, "").length
    const previewLen = 200
    const needCollapse = message.content.length > previewLen

    return (
      <div className="group flex flex-col items-end">
        <span className="text-xs font-bold mb-1 px-1 text-primary/60">你</span>
        <div className="max-w-[90%] rounded-lg border bg-accent/20 overflow-hidden">
          <div className="flex items-center gap-2 px-4 py-2 border-b bg-accent/30">
            <FileText className="h-4 w-4 text-primary shrink-0" />
            <span className="text-xs font-medium">已提取原文</span>
            {platform && <span className="text-[10px] text-muted-foreground">· 来自{platform}</span>}
            <span className="text-[10px] text-muted-foreground">· {charCount}字</span>
            {timeStr && <span className="text-[10px] text-muted-foreground/60">· {timeStr}</span>}
          </div>
          <div className="px-4 py-3">
            <p
              ref={editing ? editRef : undefined}
              contentEditable={editing}
              suppressContentEditableWarning
              onKeyDown={editing ? (e) => {
                if (e.key === "Escape") cancelEdit()
                if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); confirmEdit() }
              } : undefined}
              onBlur={editing ? confirmEdit : undefined}
              className={cn(
                "text-sm leading-relaxed whitespace-pre-wrap outline-none",
                editing && "ring-1 ring-primary/30 rounded -mx-1 px-1 -my-0.5 py-0.5"
              )}
            >
              {sourceExpanded || !needCollapse || editing
                ? message.content
                : message.content.slice(0, previewLen) + "..."}
            </p>
            {needCollapse && !editing && (
              <button
                onClick={() => setSourceExpanded(!sourceExpanded)}
                className="flex items-center gap-0.5 mt-2 text-xs text-primary hover:underline"
              >
                {sourceExpanded ? (
                  <><ChevronUp className="h-3 w-3" />收起</>
                ) : (
                  <><ChevronDown className="h-3 w-3" />展开全文</>
                )}
              </button>
            )}
          </div>
        </div>
        {editing ? (
          <div className="flex items-center gap-1 mt-1">
            <button onMouseDown={(e) => { e.preventDefault(); cancelEdit() }} className="px-2 py-0.5 text-xs rounded hover:bg-accent/50 text-muted-foreground">取消</button>
            <button onMouseDown={(e) => { e.preventDefault(); confirmEdit() }} className="px-2 py-0.5 text-xs rounded bg-primary text-primary-foreground hover:bg-primary/90">保存</button>
            <span className="text-[10px] text-muted-foreground/40 ml-1">失焦自动保存 · Esc 取消</span>
          </div>
        ) : (
          <div className="flex items-center gap-1 mt-1 opacity-0 group-hover:opacity-100 transition-opacity">
            {onEditMessage && message.id && !isStreaming && (
              <button onClick={startEdit} className="p-1 rounded hover:bg-accent/50 transition-colors text-muted-foreground hover:text-foreground" title="编辑">
                <Pencil className="h-3.5 w-3.5" />
              </button>
            )}
            <button onClick={handleCopy} className="p-1 rounded hover:bg-accent/50 transition-colors text-muted-foreground hover:text-foreground" title="复制">
              {copied ? <Check className="h-3.5 w-3.5 text-green-500" /> : <Copy className="h-3.5 w-3.5" />}
            </button>
            {onReExtract && message.id && (
              <button onClick={() => onReExtract(message.id!)} className="p-1 rounded hover:bg-accent/50 transition-colors text-muted-foreground hover:text-foreground" title="重新提取">
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            )}
            {onToLibrary && message.id && (
              <button onClick={() => onToLibrary(message.id!)} className="p-1 rounded hover:bg-accent/50 transition-colors text-muted-foreground hover:text-foreground" title="加入文案库">
                <BookmarkPlus className="h-3.5 w-3.5" />
              </button>
            )}
            {onDelete && message.id && (
              <button onClick={handleDelete} className="p-1 rounded hover:bg-accent/50 transition-colors text-muted-foreground hover:text-destructive" title="删除">
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            )}
            <span className="text-[10px] text-muted-foreground/60 ml-1">
              {charCount > 0 && `${charCount}字`}
              {timeStr && ` · ${timeStr}`}
            </span>
          </div>
        )}
      </div>
    )
  }

  return (
    <div className={cn("group flex flex-col", fullWidth ? "" : (isUser ? "items-end" : "items-start"))}>
      {/* 角色标签 */}
      <span className={cn(
        "text-xs font-bold mb-1 px-1",
        isUser ? "text-primary/60" : "text-emerald-500/60"
      )}>
        {isUser ? "你" : (message.metadata?.model_name || "AI")}
      </span>

      {/* 消息气泡 */}
      <div
        className={cn(
          "rounded-lg px-4 py-3 text-base leading-relaxed",
          fullWidth ? "w-full" : "max-w-[90%]",
          isUser
            ? "bg-primary/10 text-foreground"
            : "bg-accent/50 text-foreground",
          message.status === "failed" && "border border-destructive/50",
        )}
      >
        <span
          ref={editing ? editRef : undefined}
          contentEditable={editing}
          suppressContentEditableWarning
          onKeyDown={editing ? (e) => {
            if (e.key === "Escape") cancelEdit()
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); confirmEdit() }
          } : undefined}
          onBlur={editing ? confirmEdit : undefined}
          className={cn(
            "whitespace-pre-wrap outline-none",
            editing && "ring-1 ring-primary/30 rounded -mx-1 px-1 -my-0.5 py-0.5"
          )}
        >
          {message.content}
        </span>
        {isStreaming && !editing && (
          <span className="inline-block w-0.5 h-4 bg-primary ml-0.5 animate-pulse" />
        )}
        {images.length > 0 && (
          <div className="flex gap-1.5 mt-2 flex-wrap">
            {images.map((img, i) => (
              <img
                key={i}
                src={imgSrc(img)}
                alt={`附件 ${i + 1}`}
                className="w-20 h-20 rounded-md object-cover border cursor-pointer hover:opacity-80 transition-opacity"
                onClick={() => window.open(imgSrc(img), "_blank")}
              />
            ))}
          </div>
        )}
      </div>

      {/* 发送失败提示 */}
      {message.status === "failed" && (
        <div className="flex items-center gap-1.5 mt-1">
          <AlertCircle className="h-3.5 w-3.5 text-destructive" />
          <span className="text-xs text-destructive">发送失败</span>
          {onRetry && (
            <button
              onClick={() => onRetry(message)}
              className="text-xs text-primary hover:underline ml-1"
            >
              重发
            </button>
          )}
        </div>
      )}

      {/* 操作栏 — 编辑模式显示保存/取消，否则正常操作按钮 */}
      {editing ? (
        <div className="flex items-center gap-1 mt-1">
          <button onMouseDown={(e) => { e.preventDefault(); cancelEdit() }} className="px-2 py-0.5 text-xs rounded hover:bg-accent/50 text-muted-foreground">取消</button>
          <button onMouseDown={(e) => { e.preventDefault(); confirmEdit() }} className="px-2 py-0.5 text-xs rounded bg-primary text-primary-foreground hover:bg-primary/90">保存</button>
          <span className="text-[10px] text-muted-foreground/40 ml-1">失焦自动保存 · Esc 取消</span>
        </div>
      ) : (
        !isStreaming && message.content && <ActionButtons showRegenerate={!isUser} />
      )}

      {/* DEBUG 面板 */}
      {debugExpanded && !isUser && (
        <div className="w-full mt-2 rounded-lg border border-amber-500/30 bg-amber-500/5 overflow-hidden">
          <div className="px-3 py-1.5 bg-amber-500/10 border-b border-amber-500/20 flex items-center gap-2">
            <Bug className="h-3.5 w-3.5 text-amber-500" />
            <span className="text-xs font-medium text-amber-600 dark:text-amber-400">DEBUG</span>
          </div>
          {message.metadata?.debug_request ? (
            <div className="p-3 space-y-3 max-h-[400px] overflow-auto">
              {message.metadata.debug_context && (
                <div>
                  <div className="text-xs font-medium text-muted-foreground mb-1">上下文信息（Context）</div>
                  <pre className="text-[11px] leading-relaxed bg-background/80 rounded p-2 overflow-x-auto whitespace-pre-wrap break-all">
                    {JSON.stringify(message.metadata.debug_context, null, 2)}
                  </pre>
                </div>
              )}
              <div>
                <div className="text-xs font-medium text-muted-foreground mb-1">发送给 LLM 的消息（Request）</div>
                <pre className="text-[11px] leading-relaxed bg-background/80 rounded p-2 overflow-x-auto whitespace-pre-wrap break-all">
                  {JSON.stringify(message.metadata.debug_request, null, 2)}
                </pre>
              </div>
              {message.metadata.debug_response && (
                <div>
                  <div className="text-xs font-medium text-muted-foreground mb-1">LLM 返回结果（Response）</div>
                  <pre className="text-[11px] leading-relaxed bg-background/80 rounded p-2 overflow-x-auto whitespace-pre-wrap break-all">
                    {JSON.stringify(message.metadata.debug_response, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          ) : (
            <div className="p-3 text-xs text-muted-foreground">
              该消息无调试数据（历史消息未记录 debug 信息，新生成的消息会自动包含）
            </div>
          )}
        </div>
      )}
    </div>
  )
}
