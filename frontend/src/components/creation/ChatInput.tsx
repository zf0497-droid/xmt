import { useState, useRef, useEffect, useCallback } from "react"
import { ArrowUp, Sparkles, X, Settings2, ChevronDown, ImagePlus, Cpu } from "lucide-react"
import { Popover, PopoverTrigger, PopoverContent } from "@/components/ui/popover"

interface ImageAttachment {
  data: string
  name: string
}

const MAX_IMAGE_SIZE = 2 * 1024 * 1024
const MAX_IMAGES = 3

interface ChatInputProps {
  onSubmit: (params: {
    text: string
    sourceText?: string
    attachments?: ImageAttachment[]
    isGenerate: boolean
  }) => void
  disabled?: boolean
  prompts?: any[]
  selectedPromptId?: number | null
  onPromptChange?: (id: number) => void
  onPromptClear?: () => void
  wordCount?: number
  onWordCountChange?: (v: number) => void
  versionCount?: number
  onVersionCountChange?: (v: number) => void
  modelSlots?: string[]
  onModelSlotsChange?: (slots: string[]) => void
  contextTurns?: number
  onContextTurnsChange?: (turns: number) => void
  models?: { provider_id: string; provider_name: string; models: { slot: string; label: string }[] }[]
  onEditModules?: () => void
  onOpenSourceDialog?: () => void
  hasExtractedSource?: boolean
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result as string)
    reader.onerror = reject
    reader.readAsDataURL(file)
  })
}

function processImageFile(file: File): Promise<ImageAttachment | null> {
  if (!file.type.startsWith("image/")) return Promise.resolve(null)
  if (file.size > MAX_IMAGE_SIZE) return Promise.resolve(null)
  return fileToBase64(file).then((data) => ({ data, name: file.name || "image.png" }))
}

export function ChatInput({
  onSubmit,
  disabled,
  prompts,
  selectedPromptId,
  onPromptChange,
  onPromptClear,
  wordCount = 0,
  onWordCountChange,
  versionCount = 1,
  onVersionCountChange,
  modelSlots = ["default"],
  onModelSlotsChange,
  contextTurns = 4,
  onContextTurnsChange,
  models,
  onEditModules,
  onOpenSourceDialog,
  hasExtractedSource: hasExtractedSourceProp,
}: ChatInputProps) {
  const [text, setText] = useState("")
  const [images, setImages] = useState<ImageAttachment[]>([])
  const [promptPopoverOpen, setPromptPopoverOpen] = useState(false)
  const [customVersionInput, setCustomVersionInput] = useState(false)
  const [customVersionValue, setCustomVersionValue] = useState("")

  const ref = useRef<HTMLTextAreaElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  const validPrompts = prompts?.filter((t: any) => t.name !== "新提示词") ?? []
  const hasPrompt = selectedPromptId != null && validPrompts.length > 0
  const selectedPrompt = validPrompts.find((p: any) => p.id === selectedPromptId)
  const selectedPromptName = selectedPrompt?.name
  const requiresSource = selectedPrompt?.requires_source ?? false

  // 模式判断
  const isGenerateMode = hasPrompt
  const needsSource = isGenerateMode && requiresSource
  const hasSource = !!hasExtractedSourceProp

  // 按钮是否可点击
  const canSubmit = (() => {
    if (disabled) return false
    if (!isGenerateMode) {
      // 对话模式：需要有文本或图片
      return !!(text.trim() || images.length > 0)
    }
    if (needsSource && !hasSource) {
      // 二创模式：必须有提取文案
      return false
    }
    // 原创模式或已有素材的二创模式：可以直接点击（文本可选）
    return true
  })()

  // 动态 placeholder
  const placeholder = (() => {
    if (!isGenerateMode) return "输入消息与AI对话..."
    if (needsSource && !hasSource) return "请先提取文案后再创作..."
    if (needsSource && hasSource) return "补充创作要求（可选），或直接点击创作..."
    return "输入主题或补充要求，或直接点击创作..."
  })()

  const modelGroups = models && models.length > 0 && models[0]?.models ? models : []
  const hasModels = modelGroups.some(g => g.models.length > 0)

  const contextOptions = [
    { value: 2, label: "2轮" },
    { value: 4, label: "4轮" },
    { value: 6, label: "6轮" },
    { value: 8, label: "8轮" },
    { value: 0, label: "全部" },
  ]

  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = "auto"
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [text])

  const addImages = useCallback(async (files: File[]) => {
    const remaining = MAX_IMAGES - images.length
    if (remaining <= 0) return
    const toProcess = files.slice(0, remaining)
    const results = await Promise.all(toProcess.map(processImageFile))
    const valid = results.filter(Boolean) as ImageAttachment[]
    if (valid.length > 0) {
      setImages((prev) => [...prev, ...valid].slice(0, MAX_IMAGES))
    }
  }, [images.length])

  const handlePaste = useCallback((e: React.ClipboardEvent) => {
    const items = e.clipboardData?.items
    if (!items) return
    const imageFiles: File[] = []
    for (let i = 0; i < items.length; i++) {
      if (items[i].type.startsWith("image/")) {
        const file = items[i].getAsFile()
        if (file) imageFiles.push(file)
      }
    }
    if (imageFiles.length > 0) {
      e.preventDefault()
      addImages(imageFiles)
    }
  }, [addImages])

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    const files = Array.from(e.dataTransfer.files).filter((f) => f.type.startsWith("image/"))
    if (files.length > 0) addImages(files)
  }, [addImages])

  const removeImage = (index: number) => {
    setImages((prev) => prev.filter((_, i) => i !== index))
  }

  const handleSubmit = () => {
    if (!canSubmit) return
    const trimmed = text.trim()
    const isGenerate = isGenerateMode
    onSubmit({
      text: trimmed,
      attachments: images.length > 0 ? images : undefined,
      isGenerate,
    })
    setText("")
    setImages([])
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey && !e.ctrlKey) {
      e.preventDefault()
      handleSubmit()
    }
  }

  const handlePromptSelect = (id: number) => {
    onPromptChange?.(id)
    setPromptPopoverOpen(false)
  }

  const handleCustomVersionConfirm = () => {
    const n = parseInt(customVersionValue)
    if (n && n > 0 && n <= 10) {
      onVersionCountChange?.(n)
    }
    setCustomVersionInput(false)
    setCustomVersionValue("")
  }

  return (
    <div className="shrink-0 p-3 pb-2">
      {/* 容器式输入框 */}
      <div className="rounded-xl border bg-card shadow-sm">
        {/* 图片预览 */}
        {images.length > 0 && (
          <div className="flex gap-2 flex-wrap px-3 py-2 border-b">
            {images.map((img, i) => (
              <div key={i} className="relative group">
                <img src={img.data} alt={img.name} className="w-12 h-12 rounded-md object-cover border" />
                <button
                  onClick={() => removeImage(i)}
                  className="absolute -top-1.5 -right-1.5 w-4 h-4 rounded-full bg-destructive text-destructive-foreground flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity"
                >
                  <X className="h-2.5 w-2.5" />
                </button>
              </div>
            ))}
          </div>
        )}

        {/* 输入区域 */}
        <textarea
          ref={ref}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          onPaste={handlePaste}
          onDrop={handleDrop}
          onDragOver={(e) => e.preventDefault()}
          placeholder={placeholder}
          disabled={disabled}
          rows={1}
          className="w-full px-4 py-3 text-sm resize-none focus:outline-none leading-relaxed max-h-[160px] overflow-y-auto disabled:opacity-50 bg-transparent"
        />

        {/* 底部工具栏 */}
        <div className="flex items-center gap-1.5 px-3 py-2 border-t border-border/50 flex-wrap">
          {/* 1. 提示词选择 */}
          {validPrompts.length > 0 && (
            <Popover open={promptPopoverOpen} onOpenChange={setPromptPopoverOpen}>
              <PopoverTrigger asChild>
                <button className="flex items-center gap-1 h-7 px-2 rounded-md text-xs border hover:bg-accent/50 transition-colors">
                  <Sparkles className="h-3.5 w-3.5 text-violet-400" />
                  <span className="max-w-[80px] truncate">{selectedPromptName || "选择提示词"}</span>
                  <ChevronDown className="h-3 w-3 text-muted-foreground" />
                </button>
              </PopoverTrigger>
              <PopoverContent className="w-52 p-1" align="start" side="top">
                {/* 清除选择 */}
                {hasPrompt && onPromptClear && (
                  <>
                    <button
                      onClick={() => { onPromptClear(); setPromptPopoverOpen(false) }}
                      className="w-full text-left px-3 py-1.5 rounded-md text-xs text-muted-foreground hover:bg-accent/50 transition-colors"
                    >
                      清除选择（对话模式）
                    </button>
                    <div className="border-t my-1" />
                  </>
                )}
                {validPrompts.map((p: any) => (
                  <button
                    key={p.id}
                    onClick={() => handlePromptSelect(p.id)}
                    className={`w-full text-left px-3 py-1.5 rounded-md text-sm transition-colors ${
                      selectedPromptId === p.id
                        ? "bg-primary/10 text-primary font-medium"
                        : "hover:bg-accent/50"
                    }`}
                  >
                    <span>{p.name}</span>
                    {p.requires_source && (
                      <span className="text-[10px] text-muted-foreground ml-1">需原文</span>
                    )}
                  </button>
                ))}
                {onEditModules && (
                  <>
                    <div className="border-t my-1" />
                    <button
                      onClick={() => { onEditModules(); setPromptPopoverOpen(false) }}
                      className="w-full text-left px-3 py-1.5 rounded-md text-xs text-muted-foreground hover:bg-accent/50 transition-colors"
                    >
                      <Settings2 className="h-3 w-3 inline mr-1" />
                      管理提示词模板
                    </button>
                  </>
                )}
              </PopoverContent>
            </Popover>
          )}

          {/* 3. 模型选择 */}
          {hasModels && (
            <Popover>
              <PopoverTrigger asChild>
                <button className="flex items-center gap-1 h-7 px-2 rounded-md text-xs border hover:bg-accent/50 transition-colors">
                  <Cpu className="h-3.5 w-3.5 text-blue-400" />
                  <span className="max-w-[80px] truncate">
                    {modelSlots.length > 1
                      ? `${modelSlots.length}个模型`
                      : modelSlots[0] === "default"
                        ? "默认模型"
                        : modelGroups.flatMap(g => g.models).find(m => m.slot === modelSlots[0])?.label || modelSlots[0]}
                  </span>
                  <ChevronDown className="h-3 w-3 text-muted-foreground" />
                </button>
              </PopoverTrigger>
              <PopoverContent className="w-52 p-2" align="start" side="top">
                <p className="text-xs font-medium text-muted-foreground mb-1">模型（最多3个）</p>
                <div className="max-h-48 overflow-y-auto space-y-0.5">
                  {modelGroups.map((g) => (
                    <div key={g.provider_id}>
                      <p className="text-[10px] text-muted-foreground/60 px-1 pt-1">{g.provider_name}</p>
                      {g.models.map((m) => {
                        const checked = modelSlots.includes(m.slot)
                        return (
                          <label key={m.slot} className="flex items-center gap-2 px-2 py-1 rounded hover:bg-accent/50 cursor-pointer text-xs">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() => {
                                if (checked) {
                                  const next = modelSlots.filter((s) => s !== m.slot)
                                  onModelSlotsChange?.(next.length > 0 ? next : ["default"])
                                } else {
                                  const base = modelSlots.filter((s) => s !== "default")
                                  if (base.length < 3) {
                                    onModelSlotsChange?.([...base, m.slot])
                                  }
                                }
                              }}
                              className="rounded border-muted-foreground/30"
                            />
                            <span>{m.label}</span>
                          </label>
                        )
                      })}
                    </div>
                  ))}
                </div>
                {modelSlots.length > 1 && (
                  <p className="text-[10px] text-primary/70 px-1 mt-1">已选{modelSlots.length}个模型，将并行对比生成</p>
                )}
              </PopoverContent>
            </Popover>
          )}

          {/* 4. 创作数量 */}
          <div className="flex items-center gap-0.5 h-7 px-1 rounded-md border">
            {[1, 2, 3].map((n) => (
              <button
                key={n}
                onClick={() => { onVersionCountChange?.(n); setCustomVersionInput(false) }}
                className={`w-5 h-5 rounded text-[10px] font-medium transition-colors ${
                  versionCount === n && !customVersionInput
                    ? "bg-primary/20 text-primary"
                    : "hover:bg-accent/50 text-muted-foreground"
                }`}
                title={`生成${n}个版本`}
              >
                {n}
              </button>
            ))}
            {customVersionInput ? (
              <input
                type="number"
                min={1}
                max={10}
                value={customVersionValue}
                onChange={(e) => setCustomVersionValue(e.target.value)}
                onBlur={handleCustomVersionConfirm}
                onKeyDown={(e) => { if (e.key === "Enter") handleCustomVersionConfirm() }}
                autoFocus
                className="w-[28px] h-5 rounded text-[10px] text-center bg-card border focus:outline-none focus:ring-1 focus:ring-primary"
              />
            ) : (
              <button
                onClick={() => setCustomVersionInput(true)}
                className={`w-5 h-5 rounded text-[10px] font-medium transition-colors ${
                  versionCount > 3
                    ? "bg-primary/20 text-primary"
                    : "hover:bg-accent/50 text-muted-foreground"
                }`}
                title="自定义数量"
              >
                {versionCount > 3 ? versionCount : "n"}
              </button>
            )}
            <span className="text-[10px] text-muted-foreground ml-0.5">版</span>
          </div>

          {/* 4. 字数限制 */}
          <div className="flex items-center gap-1 h-7 px-2 rounded-md border">
            <input
              type="number"
              min={0}
              step={50}
              value={wordCount || ""}
              onChange={(e) => onWordCountChange?.(Number(e.target.value) || 0)}
              placeholder="不限"
              className="w-[40px] text-xs text-center bg-transparent focus:outline-none"
            />
            <span className="text-[10px] text-muted-foreground">字</span>
          </div>

          {/* 图片上传 */}
          <button
            onClick={() => fileRef.current?.click()}
            disabled={disabled || images.length >= MAX_IMAGES}
            className="p-1.5 rounded-md hover:bg-accent/50 transition-colors text-muted-foreground hover:text-foreground disabled:opacity-50"
            title="添加图片"
          >
            <ImagePlus className="h-3.5 w-3.5" />
          </button>
          <input
            ref={fileRef}
            type="file"
            accept="image/*"
            multiple
            className="hidden"
            onChange={(e) => {
              if (e.target.files) addImages(Array.from(e.target.files))
              e.target.value = ""
            }}
          />

          {/* 高级设置 */}
          <Popover>
            <PopoverTrigger asChild>
              <button
                className="p-1.5 rounded-md hover:bg-accent/50 transition-colors text-muted-foreground hover:text-foreground"
                title="高级设置"
              >
                <Settings2 className="h-3.5 w-3.5" />
              </button>
            </PopoverTrigger>
            <PopoverContent className="w-52" align="start" side="top">
              <div className="space-y-3">
                <p className="text-xs font-medium text-muted-foreground">高级设置</p>
                <div className="space-y-1">
                  <label className="text-xs text-muted-foreground">上下文轮数</label>
                  <select
                    value={contextTurns}
                    onChange={(e) => onContextTurnsChange?.(Number(e.target.value))}
                    className="w-full h-7 px-2 rounded-md border bg-card text-xs focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    {contextOptions.map((o) => (
                      <option key={o.value} value={o.value}>{o.label}</option>
                    ))}
                  </select>
                </div>
              </div>
            </PopoverContent>
          </Popover>

          {/* 弹性占位 */}
          <div className="flex-1" />

          {/* 二创缺素材提示 */}
          {needsSource && !hasSource && (
            <span className="text-[10px] text-amber-500 mr-1">请先提取文案</span>
          )}

          {/* 智能发送按钮 */}
          <button
            onClick={handleSubmit}
            disabled={!canSubmit}
            className={`flex items-center gap-1 h-7 px-3 rounded-lg text-xs font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${
              isGenerateMode
                ? "bg-gradient-to-r from-violet-500 to-purple-500 text-white hover:from-violet-600 hover:to-purple-600"
                : "bg-primary text-primary-foreground hover:bg-primary/90"
            }`}
          >
            {isGenerateMode ? (
              <>
                <Sparkles className="h-3 w-3" />
                <span>创作</span>
              </>
            ) : (
              <>
                <ArrowUp className="h-3.5 w-3.5" />
                <span>发送</span>
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  )
}
