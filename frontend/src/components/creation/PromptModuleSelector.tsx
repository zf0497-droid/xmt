import { useState } from "react"
import { ChevronDown, ChevronRight, GripVertical } from "lucide-react"
import { cn } from "@/lib/utils"

export interface PromptModule {
  id: number
  name: string
  slug: string
  category: string
  description: string
  prompt_text: string
  is_builtin: boolean
  sort_order: number
  is_active: boolean
}

interface PromptModuleSelectorProps {
  modules: PromptModule[]
  selectedIds: number[]
  onToggle: (id: number) => void
  onSelectAll: () => void
  onDeselectAll: () => void
  totalTokens: number
  className?: string
}

export function PromptModuleSelector({
  modules,
  selectedIds,
  onToggle,
  onSelectAll,
  onDeselectAll,
  totalTokens,
  className = "",
}: PromptModuleSelectorProps) {
  const [expandedId, setExpandedId] = useState<number | null>(null)

  const allSelected = modules.length > 0 && selectedIds.length === modules.length

  return (
    <div className={className}>
      <div className="flex items-center justify-between mb-2">
        <span className="text-sm font-medium">提示词模块</span>
        <div className="flex items-center gap-3">
          <span className="text-xs text-muted-foreground">
            已选 {selectedIds.length}/{modules.length} · ~{totalTokens} tokens
          </span>
          <button
            onClick={allSelected ? onDeselectAll : onSelectAll}
            className="text-xs text-primary hover:underline"
          >
            {allSelected ? "取消全选" : "全选"}
          </button>
        </div>
      </div>

      <div className="space-y-1 rounded-lg border p-2 bg-card/30 max-h-[300px] overflow-y-auto">
        {modules.map((mod) => {
          const isSelected = selectedIds.includes(mod.id)
          const isExpanded = expandedId === mod.id

          return (
            <div key={mod.id} className="rounded-md">
              <div
                className={cn(
                  "flex items-center gap-2 px-2 py-1.5 rounded-md transition-colors cursor-pointer",
                  isSelected ? "bg-primary/5" : "hover:bg-accent/50"
                )}
              >
                <GripVertical className="h-3.5 w-3.5 text-muted-foreground/40 shrink-0" />
                <input
                  type="checkbox"
                  checked={isSelected}
                  onChange={() => onToggle(mod.id)}
                  className="h-3.5 w-3.5 rounded border-muted-foreground/30 accent-primary shrink-0"
                />
                <button
                  className="flex-1 flex items-center gap-2 text-left min-w-0"
                  onClick={() => setExpandedId(isExpanded ? null : mod.id)}
                >
                  <span className="text-sm truncate">{mod.name}</span>
                  {mod.is_builtin && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-primary/10 text-primary shrink-0">
                      内置
                    </span>
                  )}
                  <span className="text-[10px] text-muted-foreground/60 shrink-0 ml-auto mr-1">
                    ~{Math.ceil((mod.prompt_text?.length || 0) * 1.5)}t
                  </span>
                  {isExpanded ? (
                    <ChevronDown className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
                  ) : (
                    <ChevronRight className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
                  )}
                </button>
              </div>

              {isExpanded && (
                <div className="mx-8 mt-1 mb-2 p-2 rounded border bg-card/50 text-xs text-muted-foreground whitespace-pre-wrap max-h-[150px] overflow-y-auto">
                  {mod.description && (
                    <p className="text-foreground/70 mb-1">{mod.description}</p>
                  )}
                  <p className="font-mono text-[11px] leading-relaxed">{mod.prompt_text}</p>
                </div>
              )}
            </div>
          )
        })}
        {modules.length === 0 && (
          <p className="text-sm text-muted-foreground text-center py-4">
            暂无模块，请先导入内置模块或创建自定义模块
          </p>
        )}
      </div>
    </div>
  )
}
