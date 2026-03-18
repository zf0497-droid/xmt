import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { creationApi } from "@/lib/api"
import { ChevronDown, ChevronRight, Clock, Trash2, Loader2, Eye } from "lucide-react"
import { cn } from "@/lib/utils"
import { toast } from "sonner"

interface CreationHistoryPanelProps {
  onSelect: (task: any) => void
  className?: string
}

export function CreationHistoryPanel({ onSelect, className = "" }: CreationHistoryPanelProps) {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()

  const { data, isLoading } = useQuery({
    queryKey: ["creation-tasks"],
    queryFn: () => creationApi.listTasks(),
    enabled: isOpen,
  })

  const deleteMutation = useMutation({
    mutationFn: (id: number) => creationApi.deleteTask(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["creation-tasks"] })
      toast.success("已删除")
    },
  })

  const tasks = data?.items ?? data ?? []

  return (
    <div className={`rounded-lg border bg-card/30 ${className}`}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="w-full flex items-center gap-2 px-4 py-2.5 text-sm font-medium hover:bg-accent/50 transition-colors rounded-lg"
      >
        <Clock className="h-4 w-4 text-muted-foreground" />
        创作历史
        <span className="text-xs text-muted-foreground ml-1">
          {tasks.length > 0 ? `(${tasks.length})` : ""}
        </span>
        <span className="ml-auto">
          {isOpen ? (
            <ChevronDown className="h-4 w-4 text-muted-foreground" />
          ) : (
            <ChevronRight className="h-4 w-4 text-muted-foreground" />
          )}
        </span>
      </button>

      {isOpen && (
        <div className="px-3 pb-3 max-h-[300px] overflow-y-auto">
          {isLoading && (
            <div className="flex items-center justify-center py-6">
              <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
            </div>
          )}

          {!isLoading && tasks.length === 0 && (
            <p className="text-xs text-muted-foreground text-center py-4">暂无创作记录</p>
          )}

          <div className="space-y-1">
            {tasks.map((task: any) => (
              <div
                key={task.id}
                className="flex items-center gap-2 px-2 py-2 rounded-md hover:bg-accent/50 group transition-colors"
              >
                <div className="flex-1 min-w-0 cursor-pointer" onClick={() => onSelect(task)}>
                  <div className="flex items-center gap-2">
                    <span className={cn(
                      "text-[10px] px-1.5 py-0.5 rounded font-medium",
                      task.task_type === "original" ? "bg-blue-500/10 text-blue-400" : "bg-green-500/10 text-green-400"
                    )}>
                      {task.task_type === "original" ? "原创" : "二创"}
                    </span>
                    <span className="text-sm truncate">
                      {task.topic || task.title || `任务 #${task.id}`}
                    </span>
                  </div>
                  <div className="text-[10px] text-muted-foreground/60 mt-0.5">
                    {task.created_at ? new Date(task.created_at).toLocaleString("zh-CN") : ""}
                    {task.model_slot ? ` · ${task.model_slot}` : ""}
                  </div>
                </div>

                <button
                  onClick={(e) => { e.stopPropagation(); onSelect(task) }}
                  className="p-1 rounded opacity-0 group-hover:opacity-100 transition-opacity hover:bg-accent"
                  title="查看"
                >
                  <Eye className="h-3.5 w-3.5 text-muted-foreground" />
                </button>
                <button
                  onClick={(e) => { e.stopPropagation(); deleteMutation.mutate(task.id) }}
                  className="p-1 rounded opacity-0 group-hover:opacity-100 transition-opacity hover:bg-accent"
                  title="删除"
                  disabled={deleteMutation.isPending}
                >
                  <Trash2 className="h-3.5 w-3.5 text-muted-foreground hover:text-red-400" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
