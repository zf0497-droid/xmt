import { useQuery } from "@tanstack/react-query"
import { systemApi } from "@/lib/api"
import { useSyncExternalStore, useState } from "react"
import { ChevronUp, ChevronDown, Activity, Loader2, Search, Eye, Zap, Brain, Users, Cpu } from "lucide-react"
import { cn } from "@/lib/utils"
import { subscribe as smSubscribe, getSnapshot as smGetSnapshot } from "@/lib/searchManager"

const TASK_ICONS: Record<string, typeof Activity> = {
  keyword_search: Search,
  author_monitor: Eye,
  video_monitor: Zap,
  manual_search: Search,
  post_processing: Brain,
  backfill: Users,
  arq_worker: Cpu,
}

const TASK_LABELS: Record<string, string> = {
  keyword_search: "关键词搜索",
  author_monitor: "作者监控",
  video_monitor: "视频监控",
  manual_search: "手动搜索",
  post_processing: "AI 分析",
  backfill: "数据回填",
  arq_worker: "后台任务",
}

function formatElapsed(s: number): string {
  if (s < 60) return `${s}s`
  return `${Math.floor(s / 60)}m${s % 60}s`
}

export function StatusBar() {
  const [expanded, setExpanded] = useState(false)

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
  const arq = data?.arq

  const allTasks = [...backendTasks]

  // Add ARQ worker jobs (显示在最前面，与手动任务分开)
  if (arq?.active_jobs > 0 && arq?.jobs) {
    arq.jobs.forEach((job: any) => {
      allTasks.unshift({
        type: "arq_worker",
        detail: `ARQ: ${job.function || '后台任务'}`,
        elapsed_seconds: 0,
      })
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
  const isBusy = hasTasks || throttle?.is_busy || ss.isStreaming || !!pp || backfill?.running || (arq?.active_jobs > 0)

  const progressPct = backfill?.running
    ? Math.round((backfill.done / Math.max(backfill.total, 1)) * 100)
    : pp ? Math.round((pp.step / pp.total_steps) * 100) : 0
  const showProgress = (pp && pp.status === "running") || backfill?.running

  return (
    <div className={cn(
      "fixed bottom-0 left-52 right-0 z-40 border-t transition-all",
      "bg-[#0d0d1a]/95 backdrop-blur-sm border-border/40",
      expanded ? "shadow-lg" : ""
    )}>
      {showProgress && (
        <div className="absolute top-0 left-0 right-0 h-[2px] bg-muted">
          <div
            className="h-full bg-primary transition-all duration-700 ease-out"
            style={{ width: `${progressPct}%` }}
          />
        </div>
      )}
      <div
        className="flex items-center justify-between px-4 h-7 cursor-pointer select-none"
        onClick={() => setExpanded((v) => !v)}
      >
        <div className="flex items-center gap-2 text-[11px] min-w-0 overflow-hidden">
          <div className={cn(
            "h-1.5 w-1.5 rounded-full shrink-0",
            isBusy ? "bg-amber-400 animate-pulse" : "bg-green-400"
          )} />
          {backfill?.running ? (
            <span className="flex items-center gap-1.5 text-primary truncate">
              <Loader2 className="h-2.5 w-2.5 animate-spin shrink-0" />
              回填博主数据: {backfill.current} [{backfill.done}/{backfill.total}]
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
            <span className="text-muted-foreground/50">系统空闲</span>
          )}
          {throttle?.is_busy && throttle.current_keyword && !ss.isStreaming && !pp && (
            <span className="flex items-center gap-1 text-amber-400/70 shrink-0">
              <Loader2 className="h-2.5 w-2.5 animate-spin" />
              搜索: {throttle.current_keyword}
            </span>
          )}
          {!throttle?.is_busy && throttle && throttle.remaining > 0 && !ss.isStreaming && !pp && (
            <span className="text-muted-foreground/40 shrink-0">
              搜索冷却 {Math.ceil(throttle.remaining)}s
            </span>
          )}
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {data && (
            <div className="flex items-center gap-3 text-[10px] mr-3">
              <div className="flex items-center gap-1">
                <div className={cn("h-1.5 w-1.5 rounded-full", data.redis?.status === 'ok' ? 'bg-green-400' : 'bg-red-400')} />
                <span className="text-muted-foreground/60">Redis</span>
              </div>
              <div className="flex items-center gap-1">
                <div className={cn("h-1.5 w-1.5 rounded-full", data.arq?.status === 'ok' ? 'bg-green-400' : 'bg-red-400')} />
                <span className="text-muted-foreground/60">ARQ</span>
                {data.arq?.queue_length > 0 && (
                  <span className="text-[9px] text-muted-foreground/40">({data.arq.queue_length})</span>
                )}
              </div>
            </div>
          )}
          {expanded
            ? <ChevronDown className="h-3 w-3 text-muted-foreground/50" />
            : <ChevronUp className="h-3 w-3 text-muted-foreground/50" />
          }
        </div>
      </div>

      {expanded && (
        <div className="border-t border-border/30 px-4 py-1.5 space-y-1 max-h-32 overflow-y-auto">
          {allTasks.length > 0 ? allTasks.map((task, i) => {
            const Icon = TASK_ICONS[task.type] || Activity
            return (
              <div key={i} className="flex items-center gap-2 text-[11px]">
                <Icon className="h-3 w-3 text-muted-foreground/60 shrink-0" />
                <span className="text-muted-foreground/80 min-w-0 truncate flex-1">{task.detail}</span>
                {task.elapsed_seconds > 0 && (
                  <span className="text-muted-foreground/40 font-mono shrink-0">{formatElapsed(task.elapsed_seconds)}</span>
                )}
              </div>
            )
          }) : (
            <div className="text-[11px] text-muted-foreground/40">无运行中的任务</div>
          )}
        </div>
      )}
    </div>
  )
}
