import { Plus, Trash2, PanelLeftClose, PanelLeft, MessageSquare } from "lucide-react"
import { cn } from "@/lib/utils"

interface SessionSidebarProps {
  sessions: any[]
  currentSessionId: number | null
  isOpen: boolean
  onToggle: () => void
  onSelectSession: (id: number) => void
  onNewSession: () => void
  onDeleteSession: (id: number) => void
}

function formatTime(dateStr: string): string {
  const normalized = dateStr.endsWith("Z") || dateStr.includes("+") ? dateStr : dateStr + "Z"
  const date = new Date(normalized)
  if (isNaN(date.getTime())) return ""
  const now = new Date()
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const yesterday = new Date(today.getTime() - 86400000)
  const target = new Date(date.getFullYear(), date.getMonth(), date.getDate())

  if (target.getTime() === today.getTime()) {
    return date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false })
  }
  if (target.getTime() === yesterday.getTime()) {
    return "昨天"
  }
  return `${String(date.getMonth() + 1).padStart(2, "0")}/${String(date.getDate()).padStart(2, "0")}`
}

export function SessionSidebar({
  sessions,
  currentSessionId,
  isOpen,
  onToggle,
  onSelectSession,
  onNewSession,
  onDeleteSession,
}: SessionSidebarProps) {
  return (
    <div className="relative flex">
      {/* Sidebar */}
      <div
        className={cn(
          "h-full flex flex-col bg-card/50 backdrop-blur-sm border-r transition-all duration-200 overflow-hidden",
          isOpen ? "w-[220px]" : "w-0 border-r-0"
        )}
      >
        {/* New session button */}
        <div className="p-3 border-b">
          <button
            onClick={onNewSession}
            className="flex items-center gap-2 w-full px-3 py-2 text-sm rounded-xl bg-primary/10 hover:bg-primary/20 text-primary transition-colors"
          >
            <Plus className="h-4 w-4" />
            新建对话
          </button>
        </div>

        {/* Session list */}
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {sessions.length === 0 ? (
            <div className="p-4 text-center text-xs text-muted-foreground">
              暂无对话记录
            </div>
          ) : (
            sessions.map((session) => (
              <div
                key={session.id}
                onClick={() => onSelectSession(session.id)}
                className={cn(
                  "group flex items-start gap-2 px-3 py-2.5 cursor-pointer transition-colors rounded-xl",
                  "hover:bg-accent/50",
                  currentSessionId === session.id
                    ? "bg-primary/15 ring-1 ring-primary/30"
                    : ""
                )}
              >
                <MessageSquare className="h-4 w-4 mt-0.5 shrink-0 text-muted-foreground" />
                <div className="flex-1 min-w-0">
                  <div className="text-sm truncate">
                    {session.title || "新对话"}
                  </div>
                  <div className="text-xs text-muted-foreground mt-0.5">
                    {session.updated_at
                      ? formatTime(session.updated_at)
                      : session.created_at
                        ? formatTime(session.created_at)
                        : ""}
                  </div>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    onDeleteSession(session.id)
                  }}
                  className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-destructive/20 hover:text-destructive transition-all shrink-0"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Toggle button */}
      <button
        onClick={onToggle}
        className="absolute -right-3 top-3 z-10 p-1 rounded-md bg-card border shadow-sm hover:bg-accent transition-colors"
      >
        {isOpen ? (
          <PanelLeftClose className="h-4 w-4 text-muted-foreground" />
        ) : (
          <PanelLeft className="h-4 w-4 text-muted-foreground" />
        )}
      </button>
    </div>
  )
}
