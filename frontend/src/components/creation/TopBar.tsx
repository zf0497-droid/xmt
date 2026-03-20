import { useState, useEffect } from "react"
import { PanelLeft } from "lucide-react"

interface TopBarProps {
  sessionTitle: string
  onTitleChange?: (title: string) => void
  sidebarOpen?: boolean
  onToggleSidebar?: () => void
}

export function TopBar({
  sessionTitle,
  onTitleChange,
  sidebarOpen,
  onToggleSidebar,
}: TopBarProps) {
  const [editingTitle, setEditingTitle] = useState(false)
  const [titleDraft, setTitleDraft] = useState(sessionTitle)

  useEffect(() => {
    setTitleDraft(sessionTitle)
  }, [sessionTitle])

  const handleTitleBlur = () => {
    setEditingTitle(false)
    if (titleDraft.trim() && titleDraft !== sessionTitle) {
      onTitleChange?.(titleDraft.trim())
    }
  }

  return (
    <div className="flex items-center px-4 py-2 border-b bg-card/30 shrink-0">
      {!sidebarOpen && onToggleSidebar && (
        <button
          onClick={onToggleSidebar}
          className="p-1.5 rounded-md hover:bg-accent/50 transition-colors text-muted-foreground hover:text-foreground mr-2"
          title="展开侧边栏"
        >
          <PanelLeft className="h-4 w-4" />
        </button>
      )}
      {editingTitle ? (
        <input
          value={titleDraft}
          onChange={(e) => setTitleDraft(e.target.value)}
          onBlur={handleTitleBlur}
          onKeyDown={(e) => e.key === "Enter" && handleTitleBlur()}
          autoFocus
          className="h-7 px-2 rounded border bg-card text-sm font-medium focus:outline-none focus:ring-1 focus:ring-primary w-[200px]"
        />
      ) : (
        <button
          onClick={() => setEditingTitle(true)}
          className="text-sm font-medium hover:text-primary transition-colors truncate max-w-[200px]"
          title="点击编辑标题"
        >
          {sessionTitle || "新对话"}
        </button>
      )}
    </div>
  )
}
