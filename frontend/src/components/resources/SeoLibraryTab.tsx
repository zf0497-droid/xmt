import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Plus, Trash2, Loader2, RefreshCw, Hash, Link2, Search, PenLine, Copy, AlertTriangle,
} from "lucide-react"
import { seoLibraryApi } from "@/lib/api"
import { cn } from "@/lib/utils"
import { Card } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { toast } from "sonner"

const CATEGORY_CONFIG: Record<string, { label: string; icon: any; color: string }> = {
  suggestion: { label: "搜索建议", icon: Search, color: "text-blue-400 border-blue-500/30 bg-blue-500/10" },
  hashtag: { label: "话题标签", icon: Hash, color: "text-amber-400 border-amber-500/30 bg-amber-500/10" },
  description_keyword: { label: "描述高频词", icon: Hash, color: "text-rose-400 border-rose-500/30 bg-rose-500/10" },
  related: { label: "相关关键词", icon: Link2, color: "text-emerald-400 border-emerald-500/30 bg-emerald-500/10" },
  manual: { label: "手动添加", icon: PenLine, color: "text-purple-400 border-purple-500/30 bg-purple-500/10" },
}

export default function SeoLibraryTab() {
  const queryClient = useQueryClient()
  const [filterCategory, setFilterCategory] = useState<string>("")
  const [searchText, setSearchText] = useState("")
  const [newKeyword, setNewKeyword] = useState("")
  const [clearConfirm, setClearConfirm] = useState(false)

  const { data, isLoading } = useQuery({
    queryKey: ["seo-keywords", filterCategory, searchText],
    queryFn: () => seoLibraryApi.list({
      ...(filterCategory ? { category: filterCategory } : {}),
      ...(searchText ? { search: searchText } : {}),
      sort_by: "frequency",
      page_size: 200,
    }),
  })

  const { data: stats } = useQuery({
    queryKey: ["seo-keywords-stats"],
    queryFn: () => seoLibraryApi.stats(),
  })

  const createMut = useMutation({
    mutationFn: (keyword: string) => seoLibraryApi.create({ keyword, category: "manual" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["seo-keywords"] })
      queryClient.invalidateQueries({ queryKey: ["seo-keywords-stats"] })
      setNewKeyword("")
      toast.success("关键词已添加")
    },
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => seoLibraryApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["seo-keywords"] })
      queryClient.invalidateQueries({ queryKey: ["seo-keywords-stats"] })
      toast.success("已删除")
    },
  })

  const autoCollectMut = useMutation({
    mutationFn: () => seoLibraryApi.autoCollect(),
    onSuccess: (result: any) => {
      queryClient.invalidateQueries({ queryKey: ["seo-keywords"] })
      queryClient.invalidateQueries({ queryKey: ["seo-keywords-stats"] })
      toast.success(`收集完成: 新增 ${result.created}，更新 ${result.updated}`)
    },
  })

  const clearMut = useMutation({
    mutationFn: () => seoLibraryApi.clearAll(filterCategory || undefined),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["seo-keywords"] })
      queryClient.invalidateQueries({ queryKey: ["seo-keywords-stats"] })
      setClearConfirm(false)
      toast.success(`${filterCategory ? CATEGORY_CONFIG[filterCategory]?.label : "全部"} 关键词已清除`)
    },
    onError: (e: Error) => { toast.error(`清除失败: ${e.message}`); setClearConfirm(false) },
  })

  const items = data?.items || []

  return (
    <div className="space-y-4">
      {/* Stats bar */}
      <div className="flex items-center gap-3 flex-wrap">
        <span className="text-sm text-muted-foreground">共 {stats?.total || 0} 个关键词</span>
        {Object.entries(stats?.by_category || {}).map(([cat, count]) => {
          const cfg = CATEGORY_CONFIG[cat]
          return cfg ? (
            <Badge key={cat} variant="outline" className={cn("text-[10px]", cfg.color)}>{cfg.label}: {count as number}</Badge>
          ) : null
        })}
      </div>

      {/* Actions bar */}
      <div className="flex items-center gap-2 flex-wrap">
        <div className="flex items-center gap-1">
          <button
            className={cn("px-2.5 py-1 rounded-full text-[11px] font-medium transition-colors",
              !filterCategory ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-muted"
            )}
            onClick={() => setFilterCategory("")}
          >全部</button>
          {Object.entries(CATEGORY_CONFIG).map(([key, cfg]) => (
            <button key={key}
              className={cn("px-2.5 py-1 rounded-full text-[11px] font-medium border transition-colors",
                filterCategory === key ? cfg.color : "text-muted-foreground border-border hover:bg-muted"
              )}
              onClick={() => setFilterCategory(filterCategory === key ? "" : key)}
            >{cfg.label}</button>
          ))}
        </div>
        <div className="flex-1 min-w-[200px]">
          <Input placeholder="搜索关键词..." value={searchText} onChange={(e) => setSearchText(e.target.value)} className="h-7 text-xs" />
        </div>
        <Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => autoCollectMut.mutate()} disabled={autoCollectMut.isPending}>
          {autoCollectMut.isPending ? <Loader2 className="h-3 w-3 animate-spin mr-1" /> : <RefreshCw className="h-3 w-3 mr-1" />}自动收集
        </Button>
        <Button variant="ghost" size="sm" className="h-7 text-xs text-muted-foreground hover:text-red-400" onClick={() => setClearConfirm(true)} disabled={clearMut.isPending}>
          {clearMut.isPending ? <Loader2 className="h-3 w-3 mr-1 animate-spin" /> : <Trash2 className="h-3 w-3 mr-1" />}
          清空{filterCategory ? CATEGORY_CONFIG[filterCategory]?.label : "全部"}
        </Button>
      </div>

      {clearConfirm && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/5 p-3 flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-red-400 shrink-0 mt-0.5" />
          <div className="flex-1 space-y-2">
            <p className="text-sm font-medium text-red-400">确认清空 {filterCategory ? CATEGORY_CONFIG[filterCategory]?.label : "全部"} 关键词？</p>
            <p className="text-xs text-muted-foreground">此操作不可恢复。</p>
            <div className="flex gap-2">
              <Button size="sm" variant="destructive" className="h-7 text-xs" onClick={() => clearMut.mutate()} disabled={clearMut.isPending}>
                {clearMut.isPending && <Loader2 className="h-3 w-3 mr-1 animate-spin" />}确认清空
              </Button>
              <Button size="sm" variant="ghost" className="h-7 text-xs" onClick={() => setClearConfirm(false)}>取消</Button>
            </div>
          </div>
        </div>
      )}

      {/* Add keyword */}
      <div className="flex items-center gap-2">
        <Input placeholder="输入新关键词..." value={newKeyword} onChange={(e) => setNewKeyword(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && newKeyword.trim()) createMut.mutate(newKeyword.trim()) }}
          className="h-8 text-sm flex-1" />
        <Button size="sm" className="h-8 text-xs" disabled={!newKeyword.trim() || createMut.isPending} onClick={() => createMut.mutate(newKeyword.trim())}>
          <Plus className="h-3 w-3 mr-1" />添加
        </Button>
      </div>

      {/* Keyword list */}
      {isLoading ? (
        <div className="text-sm text-muted-foreground py-8 text-center">加载中...</div>
      ) : items.length === 0 ? (
        <div className="text-sm text-muted-foreground py-8 text-center">暂无关键词，点击"自动收集"或手动添加</div>
      ) : (
        <div className="flex flex-wrap gap-2">
          {items.map((entry: any) => {
            const cfg = CATEGORY_CONFIG[entry.category] || CATEGORY_CONFIG.manual
            return (
              <div key={entry.id} className={cn("group flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs transition-colors", cfg.color)}>
                <span className="font-medium">{entry.keyword}</span>
                {entry.frequency > 1 && <span className="text-[10px] opacity-60">x{entry.frequency}</span>}
                <button className="p-0.5 rounded-full hover:bg-black/10 opacity-0 group-hover:opacity-100 transition-opacity"
                  onClick={() => { navigator.clipboard.writeText(entry.keyword); toast.success("已复制") }} title="复制"><Copy className="h-2.5 w-2.5" /></button>
                <button className="p-0.5 rounded-full hover:bg-red-500/20 opacity-0 group-hover:opacity-100 transition-opacity"
                  onClick={() => deleteMut.mutate(entry.id)} title="删除"><Trash2 className="h-2.5 w-2.5" /></button>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
