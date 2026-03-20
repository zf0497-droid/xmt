import { useState, useEffect, useRef, useMemo, useCallback } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { creationApi } from "@/lib/api"
import { toast } from "sonner"
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription } from "@/components/ui/sheet"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import {
  Plus, Trash2, Copy, ChevronDown, ChevronUp, ChevronRight,
  Loader2, BookOpen, GripVertical, Save, Building2, FileText,
} from "lucide-react"
import { ContentRefPicker } from "./ContentRefPicker"
import { ContentLibraryManager } from "./ContentLibraryManager"

interface PromptModuleEditorProps {
  open: boolean
  onClose: () => void
  promptId: number | null
  onPromptChange?: (id: number) => void
}

// ── Inline module editor (accordion item) ──

const REF_PATTERN = /\{\{ref:(\d+)\}\}/g

interface ModuleItemProps {
  mod: any
  promptId: number
  isExpanded: boolean
  onToggle: () => void
  onDelete: () => void
  onMoveUp: () => void
  onMoveDown: () => void
  isFirst: boolean
  isLast: boolean
}

function ModuleItem({
  mod, promptId, isExpanded, onToggle, onDelete,
  onMoveUp, onMoveDown, isFirst, isLast,
}: ModuleItemProps) {
  const queryClient = useQueryClient()
  const [name, setName] = useState(mod.name ?? "")
  const [promptText, setPromptText] = useState(mod.prompt_text ?? "")
  const [dirty, setDirty] = useState(false)
  const [refPickerOpen, setRefPickerOpen] = useState(false)
  const [editingName, setEditingName] = useState(false)
  const nameInputRef = useRef<HTMLInputElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // Auto-resize prompt textarea
  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = "auto"
    el.style.height = `${Math.max(el.scrollHeight, 80)}px`
  }, [promptText, isExpanded])

  useEffect(() => {
    setName(mod.name ?? "")
    setPromptText(mod.prompt_text ?? "")
    setDirty(false)
  }, [mod.id, mod.name, mod.prompt_text])

  const refIds = useMemo(() => {
    const ids: number[] = []
    let match
    const re = new RegExp(REF_PATTERN.source, "g")
    while ((match = re.exec(promptText)) !== null) {
      ids.push(parseInt(match[1]))
    }
    return ids
  }, [promptText])

  const { data: refDetails = [] } = useQuery({
    queryKey: ["resolve-refs", refIds.join(",")],
    queryFn: () => creationApi.resolveContentRefs(promptText),
    enabled: isExpanded && refIds.length > 0,
  })

  const saveMutation = useMutation({
    mutationFn: () =>
      creationApi.updatePromptModule(promptId, mod.id, {
        name, prompt_text: promptText,
      }),
    onSuccess: () => {
      toast.success("模块已保存")
      setDirty(false)
      queryClient.invalidateQueries({ queryKey: ["prompt-modules", promptId] })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const handleChange = (field: string, value: any) => {
    if (field === "name") setName(value)
    else if (field === "prompt_text") setPromptText(value)
    setDirty(true)
  }

  const handleInsertRefs = (refs: string) => {
    const ta = textareaRef.current
    if (ta) {
      const start = ta.selectionStart
      const end = ta.selectionEnd
      const before = promptText.slice(0, start)
      const after = promptText.slice(end)
      const newText = before + (before.endsWith("\n") || before === "" ? "" : "\n") + refs + "\n" + after
      setPromptText(newText)
    } else {
      setPromptText(promptText + "\n" + refs + "\n")
    }
    setDirty(true)
  }

  const handleRemoveRef = (refId: number) => {
    const newText = promptText.replace(new RegExp(`\\{\\{ref:${refId}\\}\\}\\n?`, "g"), "")
    setPromptText(newText)
    setDirty(true)
  }

  return (
    <>
      <div className="rounded-lg border bg-card/30 overflow-hidden">
        {/* Header - always visible */}
        <div
          className="flex items-center gap-2 px-3 py-2.5 cursor-pointer hover:bg-accent/30 transition-colors"
          onClick={onToggle}
        >
          <GripVertical className="h-3.5 w-3.5 text-muted-foreground/50 shrink-0" />
          {isExpanded ? (
            <ChevronDown className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
          )}
          {editingName ? (
            <input
              ref={nameInputRef}
              value={name}
              onChange={(e) => handleChange("name", e.target.value)}
              onBlur={() => setEditingName(false)}
              onKeyDown={(e) => { if (e.key === "Enter") setEditingName(false) }}
              onClick={(e) => e.stopPropagation()}
              className="flex-1 h-7 px-1.5 rounded border bg-card text-sm font-medium focus:outline-none focus:ring-1 focus:ring-primary"
              autoFocus
            />
          ) : (
            <span
              className="flex-1 text-sm font-medium truncate"
              onDoubleClick={(e) => {
                e.stopPropagation()
                setEditingName(true)
                setTimeout(() => nameInputRef.current?.select(), 0)
              }}
              title="双击编辑名称"
            >
              {name || "未命名模块"}
            </span>
          )}
          {dirty && (
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-500 shrink-0">未保存</span>
          )}
          <div className="flex items-center gap-0.5" onClick={(e) => e.stopPropagation()}>
            <button
              onClick={onMoveUp}
              disabled={isFirst}
              className="p-0.5 rounded hover:bg-accent/50 disabled:opacity-30"
              title="上移"
            >
              <ChevronUp className="h-3 w-3" />
            </button>
            <button
              onClick={onMoveDown}
              disabled={isLast}
              className="p-0.5 rounded hover:bg-accent/50 disabled:opacity-30"
              title="下移"
            >
              <ChevronDown className="h-3 w-3" />
            </button>
            <button
              onClick={onDelete}
              className="p-0.5 rounded hover:bg-accent/50 text-muted-foreground hover:text-red-400"
              title="删除模块"
            >
              <Trash2 className="h-3 w-3" />
            </button>
          </div>
        </div>

        {/* Expanded content */}
        {isExpanded && (
          <div className="px-3 pb-3 pt-1 space-y-3 border-t">
            <div className="space-y-1">
              <div className="flex items-center justify-between">
                <Label className="text-[10px] text-muted-foreground">提示词内容</Label>
                <div className="flex items-center gap-2">
                  <button
                    className="flex items-center gap-1 text-[10px] text-muted-foreground hover:text-primary transition-colors"
                    onClick={() => {
                      const tag = "{{company_profile}}"
                      const ta = textareaRef.current
                      if (ta) {
                        const start = ta.selectionStart
                        const end = ta.selectionEnd
                        const before = promptText.slice(0, start)
                        const after = promptText.slice(end)
                        const newText = before + (before.endsWith("\n") || before === "" ? "" : "\n") + tag + "\n" + after
                        setPromptText(newText)
                      } else {
                        setPromptText(promptText + "\n" + tag + "\n")
                      }
                      setDirty(true)
                    }}
                  >
                    <Building2 className="h-3 w-3" />
                    插入企业画像
                  </button>
                  <button
                    className="flex items-center gap-1 text-[10px] text-muted-foreground hover:text-primary transition-colors"
                    onClick={() => setRefPickerOpen(true)}
                  >
                    <BookOpen className="h-3 w-3" />
                    插入文案
                  </button>
                </div>
              </div>
              <textarea
                ref={textareaRef}
                value={promptText}
                onChange={(e) => handleChange("prompt_text", e.target.value)}
                placeholder="输入提示词内容..."
                className="w-full px-2.5 py-2 rounded-md border bg-card text-xs resize-none focus:outline-none focus:ring-1 focus:ring-primary leading-relaxed font-mono overflow-hidden"
                style={{ minHeight: 80 }}
              />
              {promptText && (
                <p className="text-[10px] text-muted-foreground text-right">{promptText.length} 字</p>
              )}
            </div>

            {/* Referenced content blocks */}
            {(refDetails as any[]).length > 0 && (
              <div className="space-y-1">
                <Label className="text-[10px] text-muted-foreground">已引用的文案</Label>
                <div className="space-y-1 max-h-32 overflow-y-auto">
                  {(refDetails as any[]).map((ref: any) => (
                    <div
                      key={ref.id}
                      className="flex items-start gap-1.5 px-2 py-1.5 rounded border bg-muted/30 group text-xs"
                    >
                      <div className="flex-1 min-w-0">
                        <p className="font-medium truncate">{ref.title}</p>
                        <p className="text-[10px] text-muted-foreground line-clamp-1 mt-0.5">{ref.content}</p>
                      </div>
                      <button
                        onClick={() => handleRemoveRef(ref.id)}
                        className="p-0.5 rounded opacity-0 group-hover:opacity-100 hover:bg-accent/50 transition-opacity shrink-0"
                        title="移除引用"
                      >
                        <Trash2 className="h-3 w-3 text-muted-foreground hover:text-red-400" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="flex justify-end">
              <Button
                size="sm"
                className="h-7 text-xs gap-1"
                onClick={() => saveMutation.mutate()}
                disabled={!dirty || saveMutation.isPending}
              >
                <Save className="h-3 w-3" />
                {saveMutation.isPending ? "保存中..." : "保存模块"}
              </Button>
            </div>
          </div>
        )}
      </div>

      <ContentRefPicker
        open={refPickerOpen}
        onClose={() => setRefPickerOpen(false)}
        onInsert={handleInsertRefs}
      />
    </>
  )
}

// ── Auto-resize textarea ──

function AutoTextarea({ value, onChange, placeholder, minH = 40 }: { value: string; onChange: (v: string) => void; placeholder: string; minH?: number }) {
  const ref = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = "auto"
    el.style.height = `${Math.max(el.scrollHeight, minH)}px`
  }, [value, minH])
  return (
    <textarea
      ref={ref}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      className="w-full px-2.5 py-2 rounded-md border bg-card text-xs resize-none focus:outline-none focus:ring-1 focus:ring-primary overflow-hidden"
      style={{ minHeight: minH }}
    />
  )
}

// ── Profile field editor (dynamic modules) ──

function ProfileFieldEditor() {
  const queryClient = useQueryClient()
  const [expandedId, setExpandedId] = useState<number | null>(null)

  const { data: fieldsData, isLoading } = useQuery({
    queryKey: ["profile-fields"],
    queryFn: creationApi.listProfileFields,
  })
  const fields: any[] = fieldsData ?? []

  const createMutation = useMutation({
    mutationFn: () => creationApi.createProfileField({ field_name: "新字段", field_value: "", sort_order: fields.length }),
    onSuccess: (data: any) => {
      queryClient.invalidateQueries({ queryKey: ["profile-fields"] })
      setExpandedId(data.id)
      toast.success("字段已添加")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const updateMutation = useMutation({
    mutationFn: ({ id, data }: { id: number; data: any }) => creationApi.updateProfileField(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["profile-fields"] })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: number) => creationApi.deleteProfileField(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["profile-fields"] })
      toast.success("字段已删除")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const reorderMutation = useMutation({
    mutationFn: (ids: number[]) => creationApi.reorderProfileFields(ids),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["profile-fields"] }),
    onError: (e: Error) => toast.error(e.message),
  })

  const moveField = (index: number, direction: -1 | 1) => {
    const newIndex = index + direction
    if (newIndex < 0 || newIndex >= fields.length) return
    const ids = fields.map((f: any) => f.id)
    ;[ids[index], ids[newIndex]] = [ids[newIndex], ids[index]]
    reorderMutation.mutate(ids)
  }

  return (
    <div className="flex-1 overflow-y-auto p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-medium flex items-center gap-1.5">
            <Building2 className="h-4 w-4" />
            企业画像
          </h3>
          <p className="text-[10px] text-muted-foreground mt-1">
            在模块中插入 <code className="px-1 py-0.5 rounded bg-muted text-[10px]">{"{{company_profile}}"}</code> 即可引用以下信息
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          className="h-7 text-xs gap-1"
          onClick={() => createMutation.mutate()}
          disabled={createMutation.isPending}
        >
          <Plus className="h-3 w-3" />
          添加字段
        </Button>
      </div>

      {isLoading ? (
        <div className="flex justify-center py-6">
          <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
        </div>
      ) : fields.length === 0 ? (
        <p className="text-xs text-muted-foreground text-center py-6 border rounded-lg border-dashed">
          暂无字段，点击「添加字段」开始
        </p>
      ) : (
        <div className="space-y-2">
          {fields.map((f: any, i: number) => (
            <ProfileFieldItem
              key={f.id}
              field={f}
              isExpanded={expandedId === f.id}
              onToggle={() => setExpandedId(expandedId === f.id ? null : f.id)}
              onUpdate={(data) => updateMutation.mutate({ id: f.id, data })}
              onDelete={() => {
                if (confirm("确定删除此字段？")) deleteMutation.mutate(f.id)
              }}
              onMoveUp={() => moveField(i, -1)}
              onMoveDown={() => moveField(i, 1)}
              isFirst={i === 0}
              isLast={i === fields.length - 1}
            />
          ))}
        </div>
      )}
    </div>
  )
}

function ProfileFieldItem({ field, isExpanded, onToggle, onUpdate, onDelete, onMoveUp, onMoveDown, isFirst, isLast }: {
  field: any
  isExpanded: boolean
  onToggle: () => void
  onUpdate: (data: any) => void
  onDelete: () => void
  onMoveUp: () => void
  onMoveDown: () => void
  isFirst: boolean
  isLast: boolean
}) {
  const [name, setName] = useState(field.field_name ?? "")
  const [value, setValue] = useState(field.field_value ?? "")
  const [dirty, setDirty] = useState(false)
  const [editingName, setEditingName] = useState(false)
  const nameInputRef = useRef<HTMLInputElement>(null)
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    setName(field.field_name ?? "")
    setValue(field.field_value ?? "")
    setDirty(false)
  }, [field.id, field.field_name, field.field_value])

  const scheduleAutoSave = useCallback((newName: string, newValue: string) => {
    if (saveTimer.current) clearTimeout(saveTimer.current)
    saveTimer.current = setTimeout(() => {
      onUpdate({ field_name: newName, field_value: newValue })
      setDirty(false)
    }, 800)
  }, [onUpdate])

  const handleNameChange = (v: string) => {
    setName(v)
    setDirty(true)
    scheduleAutoSave(v, value)
  }

  const handleValueChange = (v: string) => {
    setValue(v)
    setDirty(true)
    scheduleAutoSave(name, v)
  }

  return (
    <div className="rounded-lg border bg-card/30 overflow-hidden">
      {/* Header */}
      <div
        className="flex items-center gap-2 px-3 py-2.5 cursor-pointer hover:bg-accent/30 transition-colors"
        onClick={onToggle}
      >
        <GripVertical className="h-3.5 w-3.5 text-muted-foreground/50 shrink-0" />
        {isExpanded ? (
          <ChevronDown className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
        )}
        {editingName ? (
          <input
            ref={nameInputRef}
            value={name}
            onChange={(e) => handleNameChange(e.target.value)}
            onBlur={() => setEditingName(false)}
            onKeyDown={(e) => { if (e.key === "Enter") setEditingName(false) }}
            onClick={(e) => e.stopPropagation()}
            className="flex-1 h-7 px-1.5 rounded border bg-card text-sm font-medium focus:outline-none focus:ring-1 focus:ring-primary"
            autoFocus
          />
        ) : (
          <span
            className="flex-1 text-sm font-medium truncate"
            onDoubleClick={(e) => {
              e.stopPropagation()
              setEditingName(true)
              setTimeout(() => nameInputRef.current?.select(), 0)
            }}
            title="双击编辑名称"
          >
            {name || "未命名字段"}
          </span>
        )}
        {!isExpanded && value && (
          <span className="text-xs text-muted-foreground truncate max-w-[200px]">{value}</span>
        )}
        {dirty && (
          <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-500 shrink-0">保存中</span>
        )}
        <div className="flex items-center gap-0.5" onClick={(e) => e.stopPropagation()}>
          <button onClick={onMoveUp} disabled={isFirst} className="p-0.5 rounded hover:bg-accent/50 disabled:opacity-30" title="上移">
            <ChevronUp className="h-3 w-3" />
          </button>
          <button onClick={onMoveDown} disabled={isLast} className="p-0.5 rounded hover:bg-accent/50 disabled:opacity-30" title="下移">
            <ChevronDown className="h-3 w-3" />
          </button>
          <button onClick={onDelete} className="p-0.5 rounded hover:bg-accent/50 text-muted-foreground hover:text-red-400" title="删除字段">
            <Trash2 className="h-3 w-3" />
          </button>
        </div>
      </div>

      {/* Expanded: value editor */}
      {isExpanded && (
        <div className="px-3 pb-3 pt-1 border-t">
          <AutoTextarea
            value={value}
            onChange={handleValueChange}
            placeholder="填写内容..."
            minH={60}
          />
        </div>
      )}
    </div>
  )
}

// ── Main management panel ──

type TabId = "prompts" | "library" | "profile"

export function PromptModuleEditor({ open, onClose, promptId, onPromptChange }: PromptModuleEditorProps) {
  const queryClient = useQueryClient()
  const [activeTab, setActiveTab] = useState<TabId>("prompts")

  // ── Prompt list ──
  const { data: promptsData, isLoading: promptsLoading } = useQuery({
    queryKey: ["creation-prompts"],
    queryFn: creationApi.listPrompts,
    enabled: open,
  })
  const prompts: any[] = promptsData?.items ?? promptsData ?? []

  const [selectedId, setSelectedId] = useState<number | null>(promptId)
  useEffect(() => {
    if (open && promptId != null) setSelectedId(promptId)
  }, [open, promptId])

  const selectedPrompt = prompts.find((p: any) => p.id === selectedId)

  // ── Prompt basic info editing (only name + icon) ──
  const [promptForm, setPromptForm] = useState({ name: "", icon: "" })

  useEffect(() => {
    if (selectedPrompt) {
      setPromptForm({
        name: selectedPrompt.name ?? "",
        icon: selectedPrompt.icon ?? "",
      })
    }
  }, [selectedPrompt?.id])

  const promptSaveMutation = useMutation({
    mutationFn: () => creationApi.updatePrompt(selectedId!, promptForm),
    onSuccess: () => {
      toast.success("提示词已保存")
      queryClient.invalidateQueries({ queryKey: ["creation-prompts"] })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const promptCreateMutation = useMutation({
    mutationFn: () =>
      creationApi.createPrompt({
        name: "新提示词", slug: `prompt-${Date.now()}`,
      }),
    onSuccess: (data: any) => {
      queryClient.invalidateQueries({ queryKey: ["creation-prompts"] })
      setSelectedId(data.id)
      onPromptChange?.(data.id)
      toast.success("已创建新提示词")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const promptDeleteMutation = useMutation({
    mutationFn: (id: number) => creationApi.deletePrompt(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["creation-prompts"] })
      const remaining = prompts.filter((p: any) => p.id !== selectedId)
      if (remaining.length > 0) {
        setSelectedId(remaining[0].id)
        onPromptChange?.(remaining[0].id)
      } else {
        setSelectedId(null)
      }
      toast.success("提示词已删除")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const promptCloneMutation = useMutation({
    mutationFn: (id: number) => creationApi.clonePrompt(id),
    onSuccess: (data: any) => {
      queryClient.invalidateQueries({ queryKey: ["creation-prompts"] })
      setSelectedId(data.id)
      onPromptChange?.(data.id)
      toast.success("已克隆提示词")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  // ── Prompt drag reorder ──
  const dragItem = useRef<number | null>(null)
  const dragOverItem = useRef<number | null>(null)

  const promptReorderMutation = useMutation({
    mutationFn: (ids: number[]) => creationApi.reorderPrompts(ids),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["creation-prompts"] })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const handleDragStart = (index: number) => {
    dragItem.current = index
  }

  const handleDragEnter = (index: number) => {
    dragOverItem.current = index
  }

  const handleDragEnd = () => {
    if (dragItem.current === null || dragOverItem.current === null || dragItem.current === dragOverItem.current) {
      dragItem.current = null
      dragOverItem.current = null
      return
    }
    const ids = prompts.map((p: any) => p.id)
    const [removed] = ids.splice(dragItem.current, 1)
    ids.splice(dragOverItem.current, 0, removed)
    promptReorderMutation.mutate(ids)
    dragItem.current = null
    dragOverItem.current = null
  }

  // ── Modules ──
  const { data: modulesData, isLoading: modulesLoading } = useQuery({
    queryKey: ["prompt-modules", selectedId],
    queryFn: () => creationApi.getPromptModules(selectedId!),
    enabled: open && selectedId != null,
  })
  const modules: any[] = modulesData?.items ?? modulesData ?? []

  const [expandedModuleId, setExpandedModuleId] = useState<number | null>(null)

  const addModuleMutation = useMutation({
    mutationFn: () =>
      creationApi.createPromptModule(selectedId!, {
        name: "新模块", prompt_text: "", is_required: true,
      }),
    onSuccess: (data: any) => {
      queryClient.invalidateQueries({ queryKey: ["prompt-modules", selectedId] })
      setExpandedModuleId(data.id)
      toast.success("模块已添加")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const deleteModuleMutation = useMutation({
    mutationFn: (moduleId: number) => creationApi.deletePromptModule(selectedId!, moduleId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["prompt-modules", selectedId] })
      toast.success("模块已删除")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const reorderMutation = useMutation({
    mutationFn: (ids: number[]) => creationApi.reorderPromptModules(selectedId!, ids),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["prompt-modules", selectedId] })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const moveModule = useCallback((index: number, direction: -1 | 1) => {
    const newIndex = index + direction
    if (newIndex < 0 || newIndex >= modules.length) return
    const ids = modules.map((m: any) => m.id)
    ;[ids[index], ids[newIndex]] = [ids[newIndex], ids[index]]
    reorderMutation.mutate(ids)
  }, [modules, reorderMutation])

  const handleSelectPrompt = (id: number) => {
    setSelectedId(id)
    setExpandedModuleId(null)
    onPromptChange?.(id)
  }

  const isPromptDirty = selectedPrompt && (
    promptForm.name !== (selectedPrompt.name ?? "") ||
    promptForm.icon !== (selectedPrompt.icon ?? "")
  )


  return (
    <Sheet open={open} onOpenChange={(v) => !v && onClose()}>
      <SheetContent
        side="right"
        className="!max-w-[780px] !w-[780px] p-0 flex flex-col"
      >
        <SheetHeader className="px-5 pt-4 pb-0 border-b shrink-0">
          <SheetTitle className="sr-only">提示词管理</SheetTitle>
          <SheetDescription className="sr-only">管理提示词、模块和文案库</SheetDescription>
          <div className="flex gap-4 -mb-px">
            <button
              onClick={() => setActiveTab("prompts")}
              className={`pb-2.5 text-sm font-medium border-b-2 transition-colors flex items-center gap-1.5 ${
                activeTab === "prompts"
                  ? "border-primary text-primary"
                  : "border-transparent text-muted-foreground hover:text-foreground"
              }`}
            >
              <FileText className="h-3.5 w-3.5" />
              提示词
            </button>
            <button
              onClick={() => setActiveTab("library")}
              className={`pb-2.5 text-sm font-medium border-b-2 transition-colors flex items-center gap-1.5 ${
                activeTab === "library"
                  ? "border-primary text-primary"
                  : "border-transparent text-muted-foreground hover:text-foreground"
              }`}
            >
              <BookOpen className="h-3.5 w-3.5" />
              文案库
            </button>
            <button
              onClick={() => setActiveTab("profile")}
              className={`pb-2.5 text-sm font-medium border-b-2 transition-colors flex items-center gap-1.5 ${
                activeTab === "profile"
                  ? "border-primary text-primary"
                  : "border-transparent text-muted-foreground hover:text-foreground"
              }`}
            >
              <Building2 className="h-3.5 w-3.5" />
              企业画像
            </button>
          </div>
        </SheetHeader>

        {activeTab === "library" ? (
          <ContentLibraryManager />
        ) : activeTab === "profile" ? (
          <ProfileFieldEditor />
        ) : (
        <div className="flex-1 flex min-h-0">
          {/* ── Left column: prompt list ── */}
          <div className="w-[200px] border-r flex flex-col shrink-0">
            <div className="p-2 border-b">
              <Button
                variant="outline"
                size="sm"
                className="w-full h-7 text-xs gap-1"
                onClick={() => promptCreateMutation.mutate()}
                disabled={promptCreateMutation.isPending}
              >
                <Plus className="h-3 w-3" />
                新建提示词
              </Button>
            </div>

            <div className="flex-1 overflow-y-auto">
              {promptsLoading ? (
                <div className="flex justify-center py-6">
                  <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
                </div>
              ) : prompts.length === 0 ? (
                <p className="text-xs text-muted-foreground text-center py-6">暂无提示词</p>
              ) : (
                <div className="py-1">
                  {prompts.map((p: any, i: number) => (
                    <div
                      key={p.id}
                      draggable
                      onDragStart={() => handleDragStart(i)}
                      onDragEnter={() => handleDragEnter(i)}
                      onDragEnd={handleDragEnd}
                      onDragOver={(e) => e.preventDefault()}
                      className={`group flex items-center gap-1.5 px-2 py-2 cursor-pointer transition-colors ${
                        selectedId === p.id
                          ? "bg-primary/10 text-primary"
                          : "hover:bg-accent/50 text-foreground"
                      }`}
                      onClick={() => handleSelectPrompt(p.id)}
                    >
                      <GripVertical className="h-3 w-3 text-muted-foreground/40 shrink-0 cursor-grab active:cursor-grabbing" />
                      {p.icon && <span className="text-sm shrink-0">{p.icon}</span>}
                      <span className="flex-1 text-xs font-medium truncate">{p.name}</span>
                      <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity" onClick={(e) => e.stopPropagation()}>
                        <button
                          onClick={() => promptCloneMutation.mutate(p.id)}
                          className="p-0.5 rounded hover:bg-accent/50"
                          title="克隆"
                        >
                          <Copy className="h-3 w-3 text-muted-foreground" />
                        </button>
                        <button
                          onClick={() => {
                            if (confirm("确定删除此提示词？")) promptDeleteMutation.mutate(p.id)
                          }}
                          className="p-0.5 rounded hover:bg-accent/50"
                          title="删除"
                        >
                          <Trash2 className="h-3 w-3 text-muted-foreground hover:text-red-400" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

          </div>

          {/* ── Right column: editor ── */}
          <div className="flex-1 overflow-y-auto">
            {!selectedPrompt ? (
              <div className="flex items-center justify-center h-full text-sm text-muted-foreground">
                {prompts.length === 0 ? "创建一个提示词开始" : "选择一个提示词"}
              </div>
            ) : (
              <div className="p-4 space-y-5">
                {/* ── Basic info: name + icon only ── */}
                <section className="space-y-3">
                  <h3 className="text-xs font-medium text-muted-foreground uppercase tracking-wider">基本信息</h3>

                  <div className="grid grid-cols-[1fr_60px] gap-2">
                    <div className="space-y-1">
                      <Label className="text-[10px] text-muted-foreground">名称</Label>
                      <input
                        value={promptForm.name}
                        onChange={(e) => setPromptForm((p) => ({ ...p, name: e.target.value }))}
                        placeholder="如：原创文案"
                        className="w-full h-8 px-2.5 rounded-md border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                      />
                    </div>
                    <div className="space-y-1">
                      <Label className="text-[10px] text-muted-foreground">图标</Label>
                      <input
                        value={promptForm.icon}
                        onChange={(e) => setPromptForm((p) => ({ ...p, icon: e.target.value }))}
                        placeholder="emoji"
                        className="w-full h-8 px-2.5 rounded-md border bg-card text-sm text-center focus:outline-none focus:ring-1 focus:ring-primary"
                      />
                    </div>
                  </div>

                  <div className="flex justify-end">
                    <Button
                      size="sm"
                      className="h-7 text-xs gap-1"
                      onClick={() => promptSaveMutation.mutate()}
                      disabled={!isPromptDirty || promptSaveMutation.isPending}
                    >
                      <Save className="h-3 w-3" />
                      {promptSaveMutation.isPending ? "保存中..." : "保存"}
                    </Button>
                  </div>
                </section>

                <hr />

                {/* ── Modules (accordion) ── */}
                <section className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
                      模块 ({modules.length})
                    </h3>
                    <Button
                      variant="outline"
                      size="sm"
                      className="h-6 text-[10px] gap-1 px-2"
                      onClick={() => addModuleMutation.mutate()}
                      disabled={addModuleMutation.isPending}
                    >
                      <Plus className="h-3 w-3" />
                      添加模块
                    </Button>
                  </div>

                  {modulesLoading ? (
                    <div className="flex justify-center py-6">
                      <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
                    </div>
                  ) : modules.length === 0 ? (
                    <p className="text-xs text-muted-foreground text-center py-4 border rounded-lg border-dashed">
                      暂无模块，点击「添加模块」开始
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {modules.map((mod: any, i: number) => (
                        <ModuleItem
                          key={mod.id}
                          mod={mod}
                          promptId={selectedId!}
                          isExpanded={expandedModuleId === mod.id}
                          onToggle={() => setExpandedModuleId(expandedModuleId === mod.id ? null : mod.id)}
                          onDelete={() => {
                            if (confirm("确定删除此模块？")) deleteModuleMutation.mutate(mod.id)
                          }}
                          onMoveUp={() => moveModule(i, -1)}
                          onMoveDown={() => moveModule(i, 1)}
                          isFirst={i === 0}
                          isLast={i === modules.length - 1}
                        />
                      ))}
                    </div>
                  )}
                </section>
              </div>
            )}
          </div>
        </div>
        )}
      </SheetContent>
    </Sheet>
  )
}
