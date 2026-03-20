import { useQuery } from "@tanstack/react-query"
import { systemApi } from "@/lib/api"
import { useSyncExternalStore } from "react"
import { Loader2 } from "lucide-react"
import { cn } from "@/lib/utils"
import { subscribe as smSubscribe, getSnapshot as smGetSnapshot } from "@/lib/searchManager"

const TASK_LABELS: Record<string, string> = {
  keyword_search: "关键词搜索",
  author_monitor: "作者监控",
  video_monitor: "视频监控",
  manual_search: "手动搜索",
  post_processing: "AI 分析",
  backfill: "数据回填",
  queue_worker: "队列任务",
}

export function StatusBar() {
  const { data } = useQuery({
    queryKey: ["system-status"],
    queryFn: systemApi.status,
    refetchInterval: 3000,
    staleTime: 2000,
  })

  const ss = useSyncExternalStore(smSubscribe, smGetSnapshot)

  const backendTasks = data?.tasks ?? []
  const throttle = data?.throttle
  const pp = ss.postProgress
  const backfill = data?.backfill
  const queue = data?.queue

  const allTasks = [...backendTasks]

  if ((queue?.running ?? 0) > 0) {
    allTasks.unshift({
      type: "queue_worker",
      detail: `队列: ${queue?.running ?? 0} 个任务执行中`,
      elapsed_seconds: 0,
    })
  }

  if (ss.isStreaming) {
    const elapsed = ss.startedAt ? Math.floor((Date.now() - ss.startedAt) / 1000) : 0
    allTasks.unshift({
      type: "manual_search",
      detail: `搜索: ${ss.keyword} (${ss.total} 条, 第${ss.page}页)`,
      elapsed_seconds: elapsed,
    })
  }
  if (pp && pp.status === "running") {
    allTasks.unshift({
      type: "post_processing",
      detail: `${pp.label} [${pp.step}/${pp.total_steps}]`,
      elapsed_seconds: 0,
    })
  }
  if (backfill?.running) {
    allTasks.unshift({
      type: "backfill",
      detail: `回填博主数据: ${backfill.current} [${backfill.done}/${backfill.total}]`,
      elapsed_seconds: 0,
    })
  }

  const hasTasks = allTasks.length > 0
  const isBusy = hasTasks || throttle?.is_busy || ss.isStreaming || !!pp || backfill?.running

  const progressPct = backfill?.running
    ? Math.round((backfill.done / Math.max(backfill.total, 1)) * 100)
    : pp ? Math.round((pp.step / pp.total_steps) * 100) : 0
  const showProgress = (pp && pp.status === "running") || backfill?.running

  return (
    <div className="fixed bottom-0 left-52 right-0 z-40 border-t bg-[#0d0d1a]/95 backdrop-blur-sm border-border/40">
      {showProgress && (
        <div className="absolute top-0 left-0 right-0 h-[2px] bg-muted">
          <div
            className="h-full bg-primary transition-all duration-700 ease-out"
            style={{ width: `${progressPct}%` }}
          />
        </div>
      )}
      <div className="flex items-center justify-between px-4 h-7">
        <div className="flex items-center gap-2 text-[11px] min-w-0 overflow-hidden">
          <div className={cn(
            "h-1.5 w-1.5 rounded-full shrink-0",
            isBusy ? "bg-amber-400 animate-pulse" : "bg-green-400"
          )} />
          {backfill?.running ? (
            <span className="flex items-center gap-1.5 text-primary truncate">
              <Loader2 className="h-2.5 w-2.5 animate-spin shrink-0" />
              回填: {backfill.current} [{backfill.done}/{backfill.total}]
            </span>
          ) : pp && pp.status === "running" ? (
            <span className="flex items-center gap-1.5 text-primary truncate">
              <Loader2 className="h-2.5 w-2.5 animate-spin shrink-0" />
              {pp.label} [{pp.step}/{pp.total_steps}]
            </span>
          ) : hasTasks ? (
            <span className="text-muted-foreground truncate">
              {allTasks.length === 1
                ? `${TASK_LABELS[allTasks[0].type] || allTasks[0].type}: ${allTasks[0].detail}`
                : `${allTasks.length} 个任务运行中`}
            </span>
          ) : (
            <span className="text-muted-foreground/50">空闲</span>
          )}
          {throttle?.is_busy && throttle.current_keyword && !ss.isStreaming && !pp && (
            <span className="flex items-center gap-1 text-amber-400/70 shrink-0">
              <Loader2 className="h-2.5 w-2.5 animate-spin" />
              搜索: {throttle.current_keyword}
            </span>
          )}
          {!throttle?.is_busy && throttle && throttle.remaining > 0 && !ss.isStreaming && !pp && (
            <span className="text-muted-foreground/40 shrink-0">
              冷却 {Math.ceil(throttle.remaining)}s
            </span>
          )}
        </div>
        {data && (
          <div className="flex items-center gap-3 text-[10px] shrink-0">
            <div className="flex items-center gap-1">
              <div className={cn("h-1.5 w-1.5 rounded-full", data.database?.status === 'ok' ? 'bg-green-400' : 'bg-red-400')} />
              <span className="text-muted-foreground/60">PG</span>
            </div>
            <div className="flex items-center gap-1">
              <div className={cn("h-1.5 w-1.5 rounded-full", queue?.status === 'ok' ? 'bg-green-400' : 'bg-red-400')} />
              <span className="text-muted-foreground/60">队列</span>
              {(queue?.pending ?? 0) > 0 && (
                <span className="text-[9px] text-muted-foreground/40">({queue?.pending ?? 0})</span>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
