import { useState, useEffect } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { creationApi } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { X, Loader2 } from "lucide-react"
import { toast } from "sonner"
import type { PromptModule } from "./PromptModuleSelector"

interface PromptModuleEditorProps {
  module: PromptModule | null  // null = create mode
  open: boolean
  onClose: () => void
}

export function PromptModuleEditor({ module, open, onClose }: PromptModuleEditorProps) {
  const queryClient = useQueryClient()
  const isEdit = !!module

  const [name, setName] = useState("")
  const [slug, setSlug] = useState("")
  const [description, setDescription] = useState("")
  const [promptText, setPromptText] = useState("")

  useEffect(() => {
    if (module) {
      setName(module.name)
      setSlug(module.slug)
      setDescription(module.description)
      setPromptText(module.prompt_text)
    } else {
      setName("")
      setSlug("")
      setDescription("")
      setPromptText("")
    }
  }, [module, open])

  // Auto-generate slug from name
  useEffect(() => {
    if (!isEdit && name && !slug) {
      setSlug(name.replace(/\s+/g, "_").toLowerCase().replace(/[^a-z0-9_\u4e00-\u9fff]/g, ""))
    }
  }, [name, isEdit, slug])

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (isEdit && module) {
        return creationApi.updateModule(module.id, {
          name,
          description,
          prompt_text: promptText,
        })
      }
      return creationApi.createModule({
        name,
        slug: slug || name.replace(/\s+/g, "_").toLowerCase(),
        category: "custom",
        description,
        prompt_text: promptText,
      })
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["creation-modules"] })
      toast.success(isEdit ? "模块已更新" : "模块已创建")
      onClose()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60" onClick={onClose}>
      <div
        className="w-full max-w-lg rounded-xl border bg-card shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-3.5 border-b">
          <h3 className="text-sm font-semibold">
            {isEdit ? "编辑模块" : "创建模块"}
          </h3>
          <button onClick={onClose} className="p-1 rounded-md hover:bg-accent">
            <X className="h-4 w-4 text-muted-foreground" />
          </button>
        </div>

        {/* Body */}
        <div className="px-5 py-4 space-y-4">
          <div className="space-y-1.5">
            <label className="text-xs font-medium text-muted-foreground">模块名称</label>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="例如：人设风格、内容框架..."
              className="w-full h-9 px-3 rounded-md border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium text-muted-foreground">描述（可选）</label>
            <input
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="简要说明模块用途"
              className="w-full h-9 px-3 rounded-md border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label className="text-xs font-medium text-muted-foreground">提示词内容</label>
              <span className="text-[10px] text-muted-foreground/60">{promptText.length} 字</span>
            </div>
            <textarea
              value={promptText}
              onChange={(e) => setPromptText(e.target.value)}
              placeholder="输入提示词内容..."
              rows={8}
              className="w-full px-3 py-2 rounded-md border bg-card text-sm resize-none focus:outline-none focus:ring-1 focus:ring-primary font-mono text-[13px] leading-relaxed"
            />
          </div>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-2 px-5 py-3 border-t">
          <Button variant="ghost" size="sm" onClick={onClose}>
            取消
          </Button>
          <Button
            size="sm"
            onClick={() => saveMutation.mutate()}
            disabled={!name.trim() || !promptText.trim() || saveMutation.isPending}
          >
            {saveMutation.isPending && <Loader2 className="h-3.5 w-3.5 mr-1.5 animate-spin" />}
            {isEdit ? "保存" : "创建"}
          </Button>
        </div>
      </div>
    </div>
  )
}
