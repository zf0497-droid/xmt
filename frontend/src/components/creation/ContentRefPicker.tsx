import { useState, useMemo } from "react"
import { useQuery } from "@tanstack/react-query"
import { creationApi } from "@/lib/api"
import { toast } from "sonner"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { FileText, FolderOpen, CheckSquare } from "lucide-react"

type Mode = "all" | "by_category" | "pick"

interface ContentRefPickerProps {
  open: boolean
  onClose: () => void
  onInsert: (refs: string) => void
}

export function ContentRefPicker({ open, onClose, onInsert }: ContentRefPickerProps) {
  const [mode, setMode] = useState<Mode>("all")
  const [categoryId, setCategoryId] = useState<number | null>(null)
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set())

  const { data: categories = [] } = useQuery({
    queryKey: ["content-categories"],
    queryFn: () => creationApi.listContentCategories(),
    enabled: open,
  })

  const { data: contents = [], isLoading: contentsLoading } = useQuery({
    queryKey: ["contents-for-picker", categoryId],
    queryFn: () => creationApi.listContents({ category_id: categoryId! }),
    enabled: open && categoryId != null && (mode === "by_category" || mode === "pick"),
  })

  const allContents = useQuery({
    queryKey: ["contents-for-picker", null],
    queryFn: () => creationApi.listContents({}),
    enabled: open && mode === "all",
  })

  const pickContents = useQuery({
    queryKey: ["contents-for-picker", categoryId ?? "all"],
    queryFn: () =>
      categoryId != null
        ? creationApi.listContents({ category_id: categoryId })
        : creationApi.listContents({}),
    enabled: open && mode === "pick",
  })

  const displayList: any[] = useMemo(() => {
    if (mode === "pick") return pickContents.data ?? []
    return []
  }, [mode, pickContents.data])

  const handleModeChange = (m: Mode) => {
    setMode(m)
    setCategoryId(null)
    setSelectedIds(new Set())
  }

  const toggleId = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const toggleAll = () => {
    if (selectedIds.size === displayList.length) {
      setSelectedIds(new Set())
    } else {
      setSelectedIds(new Set(displayList.map((c: any) => c.id)))
    }
  }

  const handleInsert = () => {
    let ids: number[] = []

    if (mode === "all") {
      const items = allContents.data ?? []
      if (items.length === 0) {
        toast.error("暂无可用文案")
        return
      }
      ids = items.map((c: any) => c.id)
    } else if (mode === "by_category") {
      if (categoryId == null) {
        toast.error("请先选择分类")
        return
      }
      if (contents.length === 0) {
        toast.error("该分类下暂无文案")
        return
      }
      ids = contents.map((c: any) => c.id)
    } else {
      if (selectedIds.size === 0) {
        toast.error("请至少选择一条文案")
        return
      }
      ids = Array.from(selectedIds)
    }

    const refs = ids.map((id) => `{{ref:${id}}}`).join("\n")
    onInsert(refs)
    onClose()
  }

  const modes: { key: Mode; label: string; icon: typeof FileText }[] = [
    { key: "all", label: "全部文案", icon: FileText },
    { key: "by_category", label: "按分类", icon: FolderOpen },
    { key: "pick", label: "选择文案", icon: CheckSquare },
  ]

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>插入文案引用</DialogTitle>
          <DialogDescription>选择要引用的文案内容，插入后将以 {"{{ref:ID}}"} 格式嵌入</DialogDescription>
        </DialogHeader>

        <div className="space-y-4 mt-2">
          {/* Mode selector */}
          <div className="space-y-1.5">
            <Label className="text-xs">选择方式</Label>
            <div className="flex gap-2">
              {modes.map(({ key, label, icon: Icon }) => (
                <button
                  key={key}
                  onClick={() => handleModeChange(key)}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md border text-sm transition-colors ${
                    mode === key
                      ? "border-primary bg-primary/10 text-primary"
                      : "border-border bg-card text-muted-foreground hover:text-foreground hover:bg-accent/50"
                  }`}
                >
                  <Icon size={14} />
                  {label}
                </button>
              ))}
            </div>
          </div>

          {/* Category selector for by_category and pick modes */}
          {(mode === "by_category" || mode === "pick") && (
            <div className="space-y-1.5">
              <Label className="text-xs">分类</Label>
              <select
                value={categoryId ?? ""}
                onChange={(e) => {
                  const v = e.target.value
                  setCategoryId(v ? Number(v) : null)
                  setSelectedIds(new Set())
                }}
                className="w-full h-9 px-3 rounded-md border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
              >
                <option value="">
                  {mode === "pick" ? "全部分类" : "-- 请选择分类 --"}
                </option>
                {(categories as any[]).map((cat: any) => (
                  <option key={cat.id} value={cat.id}>
                    {cat.name}
                  </option>
                ))}
              </select>
            </div>
          )}

          {/* Content list for pick mode */}
          {mode === "pick" && (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label className="text-xs">
                  文案列表{displayList.length > 0 && ` (${selectedIds.size}/${displayList.length})`}
                </Label>
                {displayList.length > 0 && (
                  <button
                    onClick={toggleAll}
                    className="text-xs text-primary hover:underline"
                  >
                    {selectedIds.size === displayList.length ? "取消全选" : "全选"}
                  </button>
                )}
              </div>
              <div className="max-h-60 overflow-y-auto rounded-md border bg-card">
                {pickContents.isLoading ? (
                  <p className="p-3 text-xs text-muted-foreground text-center">加载中...</p>
                ) : displayList.length === 0 ? (
                  <p className="p-3 text-xs text-muted-foreground text-center">暂无文案</p>
                ) : (
                  displayList.map((item: any) => (
                    <label
                      key={item.id}
                      className="flex items-start gap-2 px-3 py-2 cursor-pointer hover:bg-accent/30 transition-colors border-b last:border-b-0"
                    >
                      <input
                        type="checkbox"
                        checked={selectedIds.has(item.id)}
                        onChange={() => toggleId(item.id)}
                        className="mt-0.5 rounded border"
                      />
                      <div className="min-w-0 flex-1">
                        <p className="text-sm truncate">{item.title || item.name || `文案 #${item.id}`}</p>
                        {item.content && (
                          <p className="text-xs text-muted-foreground line-clamp-2 mt-0.5">
                            {item.content}
                          </p>
                        )}
                      </div>
                    </label>
                  ))
                )}
              </div>
            </div>
          )}

          {/* Summary for all / by_category */}
          {mode === "all" && (
            <p className="text-xs text-muted-foreground">
              {allContents.isLoading
                ? "加载中..."
                : `将插入全部 ${(allContents.data ?? []).length} 条文案引用`}
            </p>
          )}
          {mode === "by_category" && categoryId != null && (
            <p className="text-xs text-muted-foreground">
              {contentsLoading
                ? "加载中..."
                : `将插入该分类下 ${contents.length} 条文案引用`}
            </p>
          )}
        </div>

        <div className="flex justify-end gap-2 mt-4">
          <Button variant="outline" size="sm" onClick={onClose}>
            取消
          </Button>
          <Button size="sm" onClick={handleInsert}>
            插入
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
