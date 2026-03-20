import { useState, useEffect } from "react"
import { useMutation } from "@tanstack/react-query"
import { creationApi } from "@/lib/api"
import { toast } from "sonner"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"

interface PromptFormDialogProps {
  open: boolean
  onClose: () => void
  prompt?: any
  onSave: () => void
}

export function PromptFormDialog({ open, onClose, prompt, onSave }: PromptFormDialogProps) {
  const [form, setForm] = useState({
    name: "",
    slug: "",
    description: "",
    icon: "",
    default_word_count: 0,
    default_version_count: 1,
  })

  useEffect(() => {
    if (open && prompt) {
      setForm({
        name: prompt.name ?? "",
        slug: prompt.slug ?? "",
        description: prompt.description ?? "",
        icon: prompt.icon ?? "",
        default_word_count: prompt.default_word_count ?? 0,
        default_version_count: prompt.default_version_count ?? 1,
      })
    } else if (open) {
      setForm({ name: "", slug: "", description: "", icon: "", default_word_count: 0, default_version_count: 1 })
    }
  }, [open, prompt])

  const mutation = useMutation({
    mutationFn: (data: typeof form) =>
      prompt
        ? creationApi.updatePrompt(prompt.id, data)
        : creationApi.createPrompt(data),
    onSuccess: () => {
      toast.success(prompt ? "提示词已更新" : "提示词已创建")
      onSave()
      onClose()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const handleSubmit = () => {
    if (!form.name.trim()) { toast.error("请填写提示词名称"); return }
    if (!form.slug.trim()) { toast.error("请填写提示词标识"); return }
    mutation.mutate(form)
  }

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{prompt ? "编辑提示词" : "新建提示词"}</DialogTitle>
          <DialogDescription>
            {prompt ? "修改提示词基本信息" : "创建一个新的提示词"}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 mt-2">
          <div className="grid grid-cols-[1fr_80px] gap-3">
            <div className="space-y-1.5">
              <Label className="text-xs">名称</Label>
              <input
                value={form.name}
                onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))}
                placeholder="如：原创文案"
                className="w-full h-9 px-3 rounded-md border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs">图标</Label>
              <input
                value={form.icon}
                onChange={(e) => setForm((p) => ({ ...p, icon: e.target.value }))}
                placeholder="emoji"
                className="w-full h-9 px-3 rounded-md border bg-card text-sm text-center focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <Label className="text-xs">标识 (slug)</Label>
            <input
              value={form.slug}
              onChange={(e) => setForm((p) => ({ ...p, slug: e.target.value }))}
              placeholder="如：original, recreate, matrix"
              className="w-full h-9 px-3 rounded-md border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </div>

          <div className="space-y-1.5">
            <Label className="text-xs">说明</Label>
            <textarea
              value={form.description}
              onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))}
              placeholder="提示词用途说明..."
              rows={2}
              className="w-full px-3 py-2 rounded-md border bg-card text-sm resize-none focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label className="text-xs">默认字数</Label>
              <input
                type="number"
                min={0}
                value={form.default_word_count}
                onChange={(e) => setForm((p) => ({ ...p, default_word_count: Number(e.target.value) || 0 }))}
                className="w-full h-9 px-3 rounded-md border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs">默认数量</Label>
              <input
                type="number"
                min={1}
                max={5}
                value={form.default_version_count}
                onChange={(e) => setForm((p) => ({ ...p, default_version_count: Number(e.target.value) || 1 }))}
                className="w-full h-9 px-3 rounded-md border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>
          </div>
        </div>

        <div className="flex justify-end gap-2 mt-4">
          <Button variant="outline" size="sm" onClick={onClose}>取消</Button>
          <Button size="sm" onClick={handleSubmit} disabled={mutation.isPending}>
            {mutation.isPending ? "保存中..." : "保存"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
