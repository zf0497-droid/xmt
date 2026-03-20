import { useState, useEffect, useRef, useMemo } from "react"
import { useMutation, useQuery } from "@tanstack/react-query"
import { creationApi } from "@/lib/api"
import { toast } from "sonner"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { BookOpen, X, Pencil } from "lucide-react"
import { ContentRefPicker } from "./ContentRefPicker"

interface ModuleFormDialogProps {
  open: boolean
  onClose: () => void
  module?: any
  templateId: number
  onSave: () => void
}

// Parse {{ref:ID}} from text
const REF_PATTERN = /\{\{ref:(\d+)\}\}/g

export function ModuleFormDialog({ open, onClose, module, templateId, onSave }: ModuleFormDialogProps) {
  const [form, setForm] = useState({
    name: "",
    description: "",
    prompt_text: "",
    is_required: false,
  })
  const [refPickerOpen, setRefPickerOpen] = useState(false)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (open && module) {
      setForm({
        name: module.name ?? "",
        description: module.description ?? "",
        prompt_text: module.prompt_text ?? "",
        is_required: module.is_required ?? false,
      })
    } else if (open) {
      setForm({ name: "", description: "", prompt_text: "", is_required: false })
    }
  }, [open, module])

  // Extract ref IDs from prompt_text
  const refIds = useMemo(() => {
    const ids: number[] = []
    let match
    const re = new RegExp(REF_PATTERN.source, "g")
    while ((match = re.exec(form.prompt_text)) !== null) {
      ids.push(parseInt(match[1]))
    }
    return ids
  }, [form.prompt_text])

  // Load referenced content details
  const { data: refDetails = [] } = useQuery({
    queryKey: ["resolve-refs", refIds.join(",")],
    queryFn: () => creationApi.resolveContentRefs(form.prompt_text),
    enabled: open && refIds.length > 0,
  })

  const mutation = useMutation({
    mutationFn: (data: typeof form) =>
      module
        ? creationApi.updateTemplateModule(templateId, module.id, data)
        : creationApi.createTemplateModule(templateId, data),
    onSuccess: () => {
      toast.success(module ? "模块已更新" : "模块已创建")
      onSave()
      onClose()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const handleSubmit = () => {
    if (!form.name.trim()) { toast.error("请填写模块名称"); return }
    if (!form.prompt_text.trim()) { toast.error("请填写提示词内容"); return }
    mutation.mutate(form)
  }

  const handleInsertRefs = (refs: string) => {
    const ta = textareaRef.current
    if (ta) {
      const start = ta.selectionStart
      const end = ta.selectionEnd
      const before = form.prompt_text.slice(0, start)
      const after = form.prompt_text.slice(end)
      const newText = before + (before.endsWith("\n") || before === "" ? "" : "\n") + refs + "\n" + after
      setForm((p) => ({ ...p, prompt_text: newText }))
    } else {
      setForm((p) => ({ ...p, prompt_text: p.prompt_text + "\n" + refs + "\n" }))
    }
  }

  const handleRemoveRef = (refId: number) => {
    const newText = form.prompt_text.replace(new RegExp(`\\{\\{ref:${refId}\\}\\}\\n?`, "g"), "")
    setForm((p) => ({ ...p, prompt_text: newText }))
  }

  return (
    <>
      <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{module ? "编辑模块" : "新建模块"}</DialogTitle>
            <DialogDescription>
              {module ? "修改模块内容" : "添加一个新的提示词模块"}
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4 mt-2">
            <div className="space-y-1.5">
              <Label className="text-xs">名称</Label>
              <input
                value={form.name}
                onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))}
                placeholder="如：风格控制、字数限制..."
                className="w-full h-9 px-3 rounded-md border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            <div className="space-y-1.5">
              <Label className="text-xs">说明（可选）</Label>
              <input
                value={form.description}
                onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))}
                placeholder="模块用途简述..."
                className="w-full h-9 px-3 rounded-md border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label className="text-xs">提示词内容</Label>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-6 px-2 text-xs text-muted-foreground hover:text-primary"
                  onClick={() => setRefPickerOpen(true)}
                >
                  <BookOpen className="h-3 w-3 mr-1" />
                  插入文案
                </Button>
              </div>
              <textarea
                ref={textareaRef}
                value={form.prompt_text}
                onChange={(e) => setForm((p) => ({ ...p, prompt_text: e.target.value }))}
                placeholder="输入提示词..."
                rows={6}
                className="w-full px-3 py-2 rounded-md border bg-card text-sm resize-none focus:outline-none focus:ring-1 focus:ring-primary leading-relaxed"
              />
              {form.prompt_text && (
                <p className="text-[10px] text-muted-foreground text-right">{form.prompt_text.length} 字</p>
              )}
            </div>

            {/* Referenced content blocks */}
            {(refDetails as any[]).length > 0 && (
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">已引用的文案</Label>
                <div className="space-y-1.5 max-h-40 overflow-y-auto">
                  {(refDetails as any[]).map((ref: any) => (
                    <div
                      key={ref.id}
                      className="flex items-start gap-2 px-2.5 py-2 rounded-md border bg-muted/30 group"
                    >
                      <div className="flex-1 min-w-0">
                        <p className="text-xs font-medium truncate">{ref.title}</p>
                        <p className="text-[10px] text-muted-foreground line-clamp-2 mt-0.5">{ref.content}</p>
                        {ref.category && (
                          <span className="text-[10px] text-primary/70 mt-0.5 inline-block">{ref.category}</span>
                        )}
                      </div>
                      <button
                        onClick={() => handleRemoveRef(ref.id)}
                        className="p-0.5 rounded opacity-0 group-hover:opacity-100 hover:bg-accent/50 transition-opacity shrink-0"
                        title="移除引用"
                      >
                        <X className="h-3 w-3 text-muted-foreground hover:text-red-400" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={form.is_required}
                onChange={(e) => setForm((p) => ({ ...p, is_required: e.target.checked }))}
                className="rounded border"
              />
              <span className="text-xs">必填模块</span>
            </label>
          </div>

          <div className="flex justify-end gap-2 mt-4">
            <Button variant="outline" size="sm" onClick={onClose}>取消</Button>
            <Button size="sm" onClick={handleSubmit} disabled={mutation.isPending}>
              {mutation.isPending ? "保存中..." : "保存"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <ContentRefPicker
        open={refPickerOpen}
        onClose={() => setRefPickerOpen(false)}
        onInsert={handleInsertRefs}
      />
    </>
  )
}
