import { useState, useEffect, useRef, useCallback } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { creationApi } from "@/lib/api"
import { toast } from "sonner"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import {
  Plus, Trash2, Pencil, FolderOpen, Copy, Check,
  ChevronDown, ChevronRight, Search, X,
} from "lucide-react"

// ── Auto-resize textarea hook ──

function useAutoResize(value: string, minH = 60) {
  const ref = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = "auto"
    el.style.height = `${Math.max(el.scrollHeight, minH)}px`
  }, [value, minH])
  return ref
}

// ── Inline content item ──

function ContentItemRow({
  item,
  categories,
  isExpanded,
  onToggle,
}: {
  item: any
  categories: any[]
  isExpanded: boolean
  onToggle: () => void
}) {
  const queryClient = useQueryClient()
  const [content, setContent] = useState(item.content ?? "")
  const [title, setTitle] = useState(item.title ?? "")
  const [categoryId, setCategoryId] = useState(item.category_id)
  const [dirty, setDirty] = useState(false)
  const [copied, setCopied] = useState(false)
  const contentRef = useAutoResize(content, 60)

  useEffect(() => {
    setContent(item.content ?? "")
    setTitle(item.title ?? "")
    setCategoryId(item.category_id)
    setDirty(false)
  }, [item.id, item.content, item.title, item.category_id])

  const updateMutation = useMutation({
    mutationFn: () =>
      creationApi.updateContent(item.id, {
        content, title, category_id: categoryId,
      }),
    onSuccess: () => {
      toast.success("已保存")
      setDirty(false)
      queryClient.invalidateQueries({ queryKey: ["contents"] })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const deleteMutation = useMutation({
    mutationFn: () => creationApi.deleteContent(item.id),
    onSuccess: () => {
      toast.success("已删除")
      queryClient.invalidateQueries({ queryKey: ["contents"] })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const handleCopy = () => {
    navigator.clipboard.writeText(item.content ?? "")
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  const preview = item.content?.slice(0, 80) ?? ""

  return (
    <div className="rounded-lg border bg-card/30 overflow-hidden">
      {/* Collapsed row */}
      <div
        className="flex items-center gap-2 px-3 py-2.5 cursor-pointer hover:bg-accent/30 transition-colors group"
        onClick={onToggle}
      >
        {isExpanded ? (
          <ChevronDown className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
        )}
        <div className="flex-1 min-w-0">
          {item.title ? (
            <p className="text-xs font-medium truncate">{item.title}</p>
          ) : null}
          <p className={`text-xs text-muted-foreground truncate ${item.title ? "mt-0.5" : ""}`}>
            {preview}{item.content?.length > 80 ? "..." : ""}
          </p>
        </div>
        <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity shrink-0" onClick={(e) => e.stopPropagation()}>
          <button onClick={handleCopy} className="p-1 rounded hover:bg-accent/50" title="复制">
            {copied ? <Check className="h-3 w-3 text-green-500" /> : <Copy className="h-3 w-3 text-muted-foreground" />}
          </button>
          <button
            onClick={() => { if (confirm("确定删除？")) deleteMutation.mutate() }}
            className="p-1 rounded hover:bg-accent/50"
            title="删除"
          >
            <Trash2 className="h-3 w-3 text-muted-foreground hover:text-red-400" />
          </button>
        </div>
        {dirty && (
          <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-500 shrink-0">未保存</span>
        )}
      </div>

      {/* Expanded editor */}
      {isExpanded && (
        <div className="px-3 pb-3 pt-1 space-y-2 border-t">
          <div className="space-y-1">
            <Label className="text-[10px] text-muted-foreground">标题（可选）</Label>
            <input
              value={title}
              onChange={(e) => { setTitle(e.target.value); setDirty(true) }}
              placeholder="不填则以内容摘要显示"
              className="w-full h-7 px-2 rounded-md border bg-card text-xs focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </div>
          <div className="space-y-1">
            <Label className="text-[10px] text-muted-foreground">内容</Label>
            <textarea
              ref={contentRef}
              value={content}
              onChange={(e) => { setContent(e.target.value); setDirty(true) }}
              className="w-full px-2 py-1.5 rounded-md border bg-card text-xs resize-none focus:outline-none focus:ring-1 focus:ring-primary leading-relaxed overflow-hidden"
              style={{ minHeight: 60 }}
            />
            {content && (
              <p className="text-[10px] text-muted-foreground text-right">{content.length} 字</p>
            )}
          </div>
          <div className="space-y-1">
            <Label className="text-[10px] text-muted-foreground">分类</Label>
            <select
              value={categoryId ?? ""}
              onChange={(e) => { setCategoryId(Number(e.target.value) || null); setDirty(true) }}
              className="w-full h-7 px-2 rounded-md border bg-card text-xs focus:outline-none focus:ring-1 focus:ring-primary"
            >
              {categories.map((cat: any) => (
                <option key={cat.id} value={cat.id}>{cat.name}</option>
              ))}
            </select>
          </div>
          <div className="flex items-center justify-between pt-1">
            <button onClick={handleCopy} className="flex items-center gap-1 text-[10px] text-muted-foreground hover:text-primary transition-colors">
              {copied ? <Check className="h-3 w-3 text-green-500" /> : <Copy className="h-3 w-3" />}
              {copied ? "已复制" : "复制全文"}
            </button>
            <Button
              size="sm"
              className="h-6 text-[10px] gap-1 px-2"
              onClick={() => updateMutation.mutate()}
              disabled={!dirty || updateMutation.isPending}
            >
              {updateMutation.isPending ? "保存中..." : "保存"}
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}

// ── Main component (embedded, no Sheet wrapper) ──

export function ContentLibraryManager() {
  const queryClient = useQueryClient()
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | null>(null)
  const [searchQuery, setSearchQuery] = useState("")
  const [expandedItemId, setExpandedItemId] = useState<number | null>(null)

  // ── Quick add state ──
  const [quickAddText, setQuickAddText] = useState("")
  const [quickAddCategoryId, setQuickAddCategoryId] = useState<number | null>(null)
  const quickAddRef = useAutoResize(quickAddText, 60)

  // ── Category dialog ──
  const [catDialogOpen, setCatDialogOpen] = useState(false)
  const [editingCategory, setEditingCategory] = useState<any>(null)
  const [catName, setCatName] = useState("")

  // ── Queries ──
  const { data: categories = [] } = useQuery({
    queryKey: ["content-categories"],
    queryFn: () => creationApi.listContentCategories(),
  })

  const { data: contents = [], isLoading: contentsLoading } = useQuery({
    queryKey: ["contents", selectedCategoryId, searchQuery],
    queryFn: () => creationApi.listContents({
      category_id: selectedCategoryId ?? undefined,
      search: searchQuery || undefined,
    }),
  })

  // Sync quickAddCategoryId with selectedCategoryId or first category
  useEffect(() => {
    if (selectedCategoryId) {
      setQuickAddCategoryId(selectedCategoryId)
    } else if ((categories as any[]).length > 0 && !quickAddCategoryId) {
      setQuickAddCategoryId((categories as any[])[0].id)
    }
  }, [selectedCategoryId, categories])

  // ── Category mutations ──
  const createCatMutation = useMutation({
    mutationFn: (data: { name: string }) => creationApi.createContentCategory(data),
    onSuccess: () => {
      toast.success("分类已创建")
      queryClient.invalidateQueries({ queryKey: ["content-categories"] })
      setCatDialogOpen(false)
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const updateCatMutation = useMutation({
    mutationFn: ({ id, data }: { id: number; data: { name: string } }) => creationApi.updateContentCategory(id, data),
    onSuccess: () => {
      toast.success("分类已更新")
      queryClient.invalidateQueries({ queryKey: ["content-categories"] })
      setCatDialogOpen(false)
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const deleteCatMutation = useMutation({
    mutationFn: (id: number) => creationApi.deleteContentCategory(id),
    onSuccess: () => {
      toast.success("分类已删除")
      queryClient.invalidateQueries({ queryKey: ["content-categories"] })
      if (selectedCategoryId !== null) setSelectedCategoryId(null)
    },
    onError: (e: Error) => toast.error(e.message),
  })

  // ── Batch create ──
  const batchCreateMutation = useMutation({
    mutationFn: (data: { texts: string[]; category_id: number }) => creationApi.batchCreateContents(data),
    onSuccess: (data: any) => {
      const count = Array.isArray(data) ? data.length : 0
      toast.success(`已添加 ${count} 条文案`)
      setQuickAddText("")
      queryClient.invalidateQueries({ queryKey: ["contents"] })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const handleQuickAdd = () => {
    if (!quickAddText.trim()) return
    const targetCategoryId = quickAddCategoryId ?? (categories as any[])[0]?.id
    if (!targetCategoryId) {
      toast.error("请先选择或创建一个分类")
      return
    }
    const texts = quickAddText.split(/\n\s*\n/).map((t) => t.trim()).filter(Boolean)
    if (texts.length === 0) return
    batchCreateMutation.mutate({ texts, category_id: targetCategoryId })
  }

  // ── Category dialog handlers ──
  const openAddCategory = () => {
    setEditingCategory(null)
    setCatName("")
    setCatDialogOpen(true)
  }

  const openRenameCategory = (cat: any) => {
    setEditingCategory(cat)
    setCatName(cat.name)
    setCatDialogOpen(true)
  }

  const handleCatSubmit = () => {
    const name = catName.trim()
    if (!name) { toast.error("请输入分类名称"); return }
    if (editingCategory) {
      updateCatMutation.mutate({ id: editingCategory.id, data: { name } })
    } else {
      createCatMutation.mutate({ name })
    }
  }

  const targetCatName = quickAddCategoryId
    ? (categories as any[]).find((c: any) => c.id === quickAddCategoryId)?.name
    : (categories as any[])[0]?.name ?? "—"

  return (
    <>
      <div className="flex flex-1 min-h-0">
        {/* ── Left sidebar: categories ── */}
        <div className="w-[180px] border-r flex flex-col bg-muted/20 shrink-0">
          <div className="flex-1 overflow-y-auto p-2 space-y-0.5">
            <button
              onClick={() => setSelectedCategoryId(null)}
              className={`w-full text-left px-3 py-2 rounded-md text-xs transition-colors ${
                selectedCategoryId === null
                  ? "bg-primary/10 text-primary font-medium"
                  : "text-muted-foreground hover:bg-accent/50 hover:text-foreground"
              }`}
            >
              <FolderOpen className="inline-block w-3.5 h-3.5 mr-1.5 -mt-0.5" />
              全部
              {selectedCategoryId === null && contents.length > 0 && (
                <span className="ml-1 text-[10px] opacity-60">({contents.length})</span>
              )}
            </button>
            {(categories as any[]).map((cat: any) => (
              <div key={cat.id} className="group relative">
                <button
                  onClick={() => setSelectedCategoryId(cat.id)}
                  className={`w-full text-left px-3 py-2 rounded-md text-xs transition-colors pr-12 ${
                    selectedCategoryId === cat.id
                      ? "bg-primary/10 text-primary font-medium"
                      : "text-muted-foreground hover:bg-accent/50 hover:text-foreground"
                  }`}
                >
                  {cat.name}
                </button>
                {!cat.is_builtin && (
                  <div className="absolute right-1 top-1/2 -translate-y-1/2 hidden group-hover:flex gap-0.5">
                    <button
                      onClick={() => openRenameCategory(cat)}
                      className="p-0.5 rounded hover:bg-accent/80 text-muted-foreground hover:text-foreground"
                    >
                      <Pencil className="w-3 h-3" />
                    </button>
                    <button
                      onClick={() => { if (confirm("确定删除此分类？")) deleteCatMutation.mutate(cat.id) }}
                      className="p-0.5 rounded hover:bg-destructive/20 text-muted-foreground hover:text-destructive"
                    >
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
          <div className="p-2 border-t">
            <Button variant="ghost" size="sm" className="w-full justify-start text-xs text-muted-foreground h-7" onClick={openAddCategory}>
              <Plus className="w-3 h-3 mr-1" />
              添加分类
            </Button>
          </div>
        </div>

        {/* ── Right area ── */}
        <div className="flex-1 flex flex-col overflow-hidden">
          {/* Search bar */}
          <div className="px-3 py-2 border-b flex items-center gap-2">
            <div className="flex-1 relative">
              <Search className="absolute left-2 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="搜索文案..."
                className="w-full h-7 pl-7 pr-7 rounded-md border bg-card text-xs focus:outline-none focus:ring-1 focus:ring-primary"
              />
              {searchQuery && (
                <button
                  onClick={() => setSearchQuery("")}
                  className="absolute right-2 top-1/2 -translate-y-1/2"
                >
                  <X className="h-3 w-3 text-muted-foreground hover:text-foreground" />
                </button>
              )}
            </div>
            <span className="text-[10px] text-muted-foreground shrink-0">
              {contents.length} 条
            </span>
          </div>

          {/* Quick add area */}
          <div className="px-3 py-2 border-b space-y-1.5">
            <textarea
              ref={quickAddRef}
              value={quickAddText}
              onChange={(e) => setQuickAddText(e.target.value)}
              placeholder="粘贴文案内容，空行分隔可批量添加多条..."
              className="w-full px-2.5 py-2 rounded-md border bg-card text-xs resize-none focus:outline-none focus:ring-1 focus:ring-primary leading-relaxed overflow-hidden"
              style={{ minHeight: 60 }}
            />
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 flex-1 min-w-0">
                <select
                  value={quickAddCategoryId ?? ""}
                  onChange={(e) => setQuickAddCategoryId(Number(e.target.value) || null)}
                  className="h-6 px-1.5 rounded-md border bg-card text-[10px] focus:outline-none focus:ring-1 focus:ring-primary max-w-[120px]"
                >
                  {(categories as any[]).map((cat: any) => (
                    <option key={cat.id} value={cat.id}>{cat.name}</option>
                  ))}
                </select>
                <p className="text-[10px] text-muted-foreground truncate">
                  {quickAddText.trim()
                    ? `${quickAddText.split(/\n\s*\n/).map((t) => t.trim()).filter(Boolean).length} 条`
                    : "空行分隔批量录入"}
                </p>
              </div>
              <Button
                size="sm"
                className="h-6 text-[10px] gap-1 px-2 shrink-0"
                onClick={handleQuickAdd}
                disabled={!quickAddText.trim() || batchCreateMutation.isPending}
              >
                <Plus className="h-3 w-3" />
                {batchCreateMutation.isPending ? "添加中..." : "添加"}
              </Button>
            </div>
          </div>

          {/* Content list */}
          <div className="flex-1 overflow-y-auto p-3 space-y-1.5">
            {contentsLoading ? (
              <div className="flex items-center justify-center h-32 text-xs text-muted-foreground">
                加载中...
              </div>
            ) : contents.length === 0 ? (
              <div className="flex flex-col items-center justify-center h-32 text-muted-foreground text-xs">
                <FolderOpen className="w-6 h-6 mb-2 opacity-40" />
                {searchQuery ? "未找到匹配文案" : "暂无文案，在上方粘贴内容添加"}
              </div>
            ) : (
              (contents as any[]).map((item: any) => (
                <ContentItemRow
                  key={item.id}
                  item={item}
                  categories={categories as any[]}
                  isExpanded={expandedItemId === item.id}
                  onToggle={() => setExpandedItemId(expandedItemId === item.id ? null : item.id)}
                />
              ))
            )}
          </div>
        </div>
      </div>

      {/* ── Category add/rename dialog ── */}
      <Dialog open={catDialogOpen} onOpenChange={(v) => !v && setCatDialogOpen(false)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editingCategory ? "重命名分类" : "添加分类"}</DialogTitle>
            <DialogDescription>
              {editingCategory ? "修改分类名称" : "创建一个新的文案分类"}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 mt-2">
            <div className="space-y-1.5">
              <Label className="text-xs">分类名称</Label>
              <input
                value={catName}
                onChange={(e) => setCatName(e.target.value)}
                placeholder="如：产品文案、活动文案..."
                className="w-full h-9 px-3 rounded-md border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                onKeyDown={(e) => e.key === "Enter" && handleCatSubmit()}
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 mt-4">
            <Button variant="outline" size="sm" onClick={() => setCatDialogOpen(false)}>取消</Button>
            <Button size="sm" onClick={handleCatSubmit} disabled={createCatMutation.isPending || updateCatMutation.isPending}>
              {(createCatMutation.isPending || updateCatMutation.isPending) ? "保存中..." : "保存"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  )
}
