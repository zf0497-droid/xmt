import { useState, useEffect } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { creationApi } from "@/lib/api"
import { toast } from "sonner"
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription } from "@/components/ui/sheet"
import { Button } from "@/components/ui/button"
import { Plus, Trash2, ChevronUp, ChevronDown, Pencil, Loader2 } from "lucide-react"
import { ModuleFormDialog } from "./ModuleFormDialog"

interface TemplateModuleEditorProps {
  open: boolean
  onClose: () => void
  templateId: number | null
}

export function TemplateModuleEditor({ open, onClose, templateId }: TemplateModuleEditorProps) {
  const queryClient = useQueryClient()
  const [editingModule, setEditingModule] = useState<any>(null)
  const [moduleDialogOpen, setModuleDialogOpen] = useState(false)

  const { data, isLoading } = useQuery({
    queryKey: ["template-modules", templateId],
    queryFn: () => creationApi.getTemplateModules(templateId!),
    enabled: open && templateId != null,
  })

  const modules: any[] = data?.items ?? data ?? []

  const deleteMutation = useMutation({
    mutationFn: (moduleId: number) => creationApi.deleteTemplateModule(templateId!, moduleId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["template-modules", templateId] })
      toast.success("模块已删除")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const reorderMutation = useMutation({
    mutationFn: (ids: number[]) => creationApi.reorderTemplateModules(templateId!, ids),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["template-modules", templateId] })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const moveModule = (index: number, direction: -1 | 1) => {
    const newIndex = index + direction
    if (newIndex < 0 || newIndex >= modules.length) return
    const ids = modules.map((m: any) => m.id)
    ;[ids[index], ids[newIndex]] = [ids[newIndex], ids[index]]
    reorderMutation.mutate(ids)
  }

  const handleAddModule = () => {
    setEditingModule(null)
    setModuleDialogOpen(true)
  }

  const handleEditModule = (mod: any) => {
    setEditingModule(mod)
    setModuleDialogOpen(true)
  }

  const handleModuleSaved = () => {
    setModuleDialogOpen(false)
    setEditingModule(null)
    queryClient.invalidateQueries({ queryKey: ["template-modules", templateId] })
  }

  return (
    <>
      <Sheet open={open} onOpenChange={(v) => !v && onClose()}>
        <SheetContent side="right" className="overflow-y-auto p-6">
          <SheetHeader className="mb-4">
            <SheetTitle>模板模块管理</SheetTitle>
            <SheetDescription>管理当前模板的提示词模块</SheetDescription>
          </SheetHeader>

          {isLoading && (
            <div className="flex justify-center py-8">
              <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
            </div>
          )}

          {!isLoading && modules.length === 0 && (
            <p className="text-sm text-muted-foreground text-center py-8">暂无模块</p>
          )}

          <div className="space-y-2">
            {modules.map((mod: any, i: number) => (
              <div
                key={mod.id}
                className="flex items-center gap-2 p-3 rounded-lg border bg-card/30 group"
              >
                <div className="flex flex-col gap-0.5">
                  <button
                    onClick={() => moveModule(i, -1)}
                    disabled={i === 0}
                    className="p-0.5 rounded hover:bg-accent/50 disabled:opacity-30"
                  >
                    <ChevronUp className="h-3 w-3" />
                  </button>
                  <button
                    onClick={() => moveModule(i, 1)}
                    disabled={i === modules.length - 1}
                    className="p-0.5 rounded hover:bg-accent/50 disabled:opacity-30"
                  >
                    <ChevronDown className="h-3 w-3" />
                  </button>
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium truncate">{mod.name}</p>
                  {mod.description && (
                    <p className="text-[10px] text-muted-foreground truncate">{mod.description}</p>
                  )}
                </div>
                {mod.is_required && (
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-primary/10 text-primary shrink-0">必填</span>
                )}
                <button
                  onClick={() => handleEditModule(mod)}
                  className="p-1 rounded opacity-0 group-hover:opacity-100 hover:bg-accent/50 transition-opacity"
                >
                  <Pencil className="h-3.5 w-3.5 text-muted-foreground" />
                </button>
                <button
                  onClick={() => deleteMutation.mutate(mod.id)}
                  disabled={deleteMutation.isPending}
                  className="p-1 rounded opacity-0 group-hover:opacity-100 hover:bg-accent/50 transition-opacity"
                >
                  <Trash2 className="h-3.5 w-3.5 text-muted-foreground hover:text-red-400" />
                </button>
              </div>
            ))}
          </div>

          <Button
            variant="outline"
            size="sm"
            className="w-full mt-4"
            onClick={handleAddModule}
          >
            <Plus className="h-3.5 w-3.5 mr-1.5" />
            添加模块
          </Button>
        </SheetContent>
      </Sheet>

      {templateId && (
        <ModuleFormDialog
          open={moduleDialogOpen}
          onClose={() => { setModuleDialogOpen(false); setEditingModule(null) }}
          module={editingModule}
          templateId={templateId}
          onSave={handleModuleSaved}
        />
      )}
    </>
  )
}
