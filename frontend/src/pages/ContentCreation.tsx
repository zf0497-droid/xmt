import { useState, useCallback, useRef } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Sparkles, Loader2, RefreshCw, Plus, Download, Copy, Check,
  PenTool, Repeat2, Settings2,
} from "lucide-react"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { creationApi } from "@/lib/api"
import { toast } from "sonner"
import { PromptModuleSelector, type PromptModule } from "@/components/creation/PromptModuleSelector"
import { ModelSlotSelector } from "@/components/creation/ModelSlotSelector"
import { UrlExtractor } from "@/components/creation/UrlExtractor"
import { VersionTabs } from "@/components/creation/VersionTabs"
import { SideBySideComparison } from "@/components/creation/SideBySideComparison"
import { TokenCounter } from "@/components/creation/TokenCounter"
import { CreationHistoryPanel } from "@/components/creation/CreationHistoryPanel"
import { PromptModuleEditor } from "@/components/creation/PromptModuleEditor"

type CreationMode = "original" | "recreate"

interface Version {
  index: number
  text: string
}

// SSE stream reader helper — 解析 "event: xxx\ndata: {...}" 格式
async function consumeSSE(
  response: Response,
  onEvent: (event: string, data: any) => void,
  onDone: () => void,
  onError: (msg: string) => void,
) {
  if (!response.ok) {
    const err = await response.json().catch(() => ({ detail: "请求失败" }))
    onError(err.detail || `HTTP ${response.status}`)
    return
  }

  const reader = response.body?.getReader()
  if (!reader) {
    onError("无法读取响应流")
    return
  }

  const decoder = new TextDecoder()
  let buffer = ""

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const parts = buffer.split("\n\n")
      buffer = parts.pop() || ""

      for (const part of parts) {
        let eventType = "message"
        let dataStr = ""
        for (const line of part.split("\n")) {
          if (line.startsWith("event: ")) eventType = line.slice(7).trim()
          else if (line.startsWith("data: ")) dataStr = line.slice(6).trim()
        }
        if (!dataStr) continue
        try {
          const parsed = JSON.parse(dataStr)
          onEvent(eventType, parsed)
        } catch {
          // skip unparseable
        }
      }
    }
    onDone()
  } catch (e: any) {
    onError(e.message || "流式读取失败")
  }
}

export default function ContentCreation() {
  const queryClient = useQueryClient()

  // ── State ──
  const [mode, setMode] = useState<CreationMode>("original")
  const [modelSlot, setModelSlot] = useState("default")
  const [count, setCount] = useState(1)
  const [topic, setTopic] = useState("")
  const [selectedModuleIds, setSelectedModuleIds] = useState<number[]>([])

  // Recreate state
  const [sourceText, setSourceText] = useState("")
  const [sourceMeta, setSourceMeta] = useState<{ title?: string; platform?: string }>({})

  // Results
  const [versions, setVersions] = useState<Version[]>([])
  const [activeVersionIndex, setActiveVersionIndex] = useState(0)
  const [isStreaming, setIsStreaming] = useState(false)
  const [streamingVersionIndex, setStreamingVersionIndex] = useState(0)
  const abortRef = useRef<AbortController | null>(null)

  // Module editor
  const [editorOpen, setEditorOpen] = useState(false)
  const [editingModule, setEditingModule] = useState<PromptModule | null>(null)

  // Copied state
  const [copied, setCopied] = useState(false)

  // ── Queries ──
  const { data: modulesData } = useQuery({
    queryKey: ["creation-modules"],
    queryFn: creationApi.listModules,
  })

  const modules: PromptModule[] = modulesData?.items ?? modulesData ?? []

  const seedMutation = useMutation({
    mutationFn: creationApi.seedModules,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["creation-modules"] })
      toast.success("内置模块已导入")
    },
    onError: (e: Error) => toast.error(e.message),
  })

  // ── Derived ──
  const totalTokens = modules
    .filter((m) => selectedModuleIds.includes(m.id))
    .reduce((sum, m) => sum + Math.ceil((m.prompt_text?.length || 0) * 1.5), 0)

  const topicTokenEstimate = Math.ceil(topic.length * 1.5)

  // ── Module toggle handlers ──
  const handleToggleModule = useCallback((id: number) => {
    setSelectedModuleIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    )
  }, [])

  const handleSelectAllModules = useCallback(() => {
    setSelectedModuleIds(modules.map((m) => m.id))
  }, [modules])

  const handleDeselectAllModules = useCallback(() => {
    setSelectedModuleIds([])
  }, [])

  // ── Generate ──
  const handleGenerate = useCallback(async () => {
    setIsStreaming(true)
    setVersions([])
    setActiveVersionIndex(0)

    const newVersions: Version[] = []
    for (let i = 0; i < count; i++) {
      newVersions.push({ index: i, text: "" })
    }
    setVersions([...newVersions])

    try {
      for (let i = 0; i < count; i++) {
        setStreamingVersionIndex(i)
        setActiveVersionIndex(i)

        const ids = selectedModuleIds.length > 0 ? selectedModuleIds : []
        let response: Response

        if (mode === "original") {
          response = await creationApi.generateStream({
            module_ids: ids,
            model_slot: modelSlot,
            version_count: 1,
            topic: topic || "",
          })
        } else {
          response = await creationApi.recreateStream({
            module_ids: ids,
            model_slot: modelSlot,
            version_count: 1,
            source_text: sourceText || "",
            source_url: "",
            source_platform: "",
          })
        }

        await consumeSSE(
          response,
          (event, data) => {
            if (event === "token") {
              // 流式 token 追加
              newVersions[i] = {
                index: i,
                text: newVersions[i].text + (data.text ?? ""),
              }
              setVersions([...newVersions])
            } else if (event === "version_done") {
              // 单版本完成，用完整文本覆盖
              if (data.text) {
                newVersions[i] = { index: i, text: data.text }
                setVersions([...newVersions])
              }
            } else if (event === "error") {
              toast.error(`版本 ${i + 1}: ${data.message || "生成失败"}`)
            }
          },
          () => { },
          (msg) => {
            toast.error(`版本 ${i + 1} 生成失败: ${msg}`)
          }
        )
      }
    } catch (e: any) {
      toast.error(e.message || "生成失败")
    } finally {
      setIsStreaming(false)
      queryClient.invalidateQueries({ queryKey: ["creation-tasks"] })
    }
  }, [mode, topic, selectedModuleIds, modelSlot, count, sourceText, queryClient])

  // ── Copy result ──
  const handleCopyResult = useCallback(async () => {
    const text = versions[activeVersionIndex]?.text
    if (!text) return
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }, [versions, activeVersionIndex])

  // ── History select ──
  const handleHistorySelect = useCallback((task: any) => {
    // 后端返回 result_versions: string[]
    const results = task.result_versions || []
    if (results.length > 0) {
      setVersions(results.map((text: string, i: number) => ({ index: i, text })))
      setActiveVersionIndex(0)
    }
    if (task.task_type) setMode(task.task_type as CreationMode)
    if (task.topic) setTopic(task.topic)
    if (task.source_text) setSourceText(task.source_text)
  }, [])

  const canGenerate = mode === "original"
    ? (topic.trim() || selectedModuleIds.length > 0)
    : (sourceText.trim())

  return (
    <div className="space-y-0 -mt-4 -mx-6">
      {/* ── Top Bar ── */}
      <div className="sticky top-14 z-20 bg-card/90 backdrop-blur-sm border-b px-6">
        <div className="flex items-center gap-3 h-11">
          <Sparkles className="h-4 w-4 text-primary" />
          <span className="text-sm font-semibold">文案创作</span>

          <div className="ml-auto flex items-center gap-3">
            <ModelSlotSelector value={modelSlot} onChange={setModelSlot} />

            <div className="flex items-center gap-1.5">
              <span className="text-xs text-muted-foreground">数量</span>
              <select
                value={count}
                onChange={(e) => setCount(Number(e.target.value))}
                className="h-7 px-1.5 rounded border bg-card text-xs text-foreground focus:outline-none"
              >
                {[1, 2, 3, 5].map((n) => (
                  <option key={n} value={n}>{n}</option>
                ))}
              </select>
            </div>
          </div>
        </div>
      </div>

      <div className="px-6 py-4 space-y-5 max-w-4xl mx-auto">
        {/* ── Mode Switch ── */}
        <div className="flex items-center gap-1 p-1 rounded-lg bg-card/50 border w-fit">
          <button
            onClick={() => setMode("original")}
            className={cn(
              "flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-all",
              mode === "original"
                ? "bg-primary/10 text-primary"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            <PenTool className="h-3.5 w-3.5" />
            原创
          </button>
          <button
            onClick={() => setMode("recreate")}
            className={cn(
              "flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-all",
              mode === "recreate"
                ? "bg-primary/10 text-primary"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            <Repeat2 className="h-3.5 w-3.5" />
            二创
          </button>
        </div>

        {/* ── Recreate Source ── */}
        {mode === "recreate" && (
          <div className="space-y-3">
            <UrlExtractor
              onExtracted={(text, meta) => {
                setSourceText(text)
                setSourceMeta(meta || {})
                const source = meta?.filename ? `文件识别成功（${meta.filename}）` : meta?.platform ? `${meta.platform}文案提取成功` : "内容提取成功"
                toast.success(source)
              }}
            />
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-muted-foreground">
                原文内容
                {sourceMeta.title && (
                  <span className="ml-2 text-foreground/60">- {sourceMeta.title}</span>
                )}
              </label>
              <textarea
                value={sourceText}
                onChange={(e) => setSourceText(e.target.value)}
                placeholder="粘贴原文内容，或通过上方链接提取..."
                rows={5}
                className="w-full px-3 py-2 rounded-md border bg-card text-sm resize-none focus:outline-none focus:ring-1 focus:ring-primary leading-relaxed"
              />
              {sourceText && (
                <TokenCounter
                  charCount={sourceText.length}
                  tokenEstimate={Math.ceil(sourceText.length * 1.5)}
                />
              )}
            </div>
          </div>
        )}

        {/* ── Topic Input ── */}
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-muted-foreground">
            主题 / 创作方向{mode === "recreate" ? "（可选）" : ""}
          </label>
          <input
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder={mode === "original" ? "输入创作主题..." : "可补充改写方向..."}
            className="w-full h-9 px-3 rounded-md border bg-card text-sm placeholder:text-muted-foreground/50 focus:outline-none focus:ring-1 focus:ring-primary"
          />
          {topic && (
            <TokenCounter
              charCount={topic.length}
              tokenEstimate={topicTokenEstimate}
              className="mt-1"
            />
          )}
        </div>

        {/* ── Prompt Modules ── */}
        <div className="space-y-2">
          <PromptModuleSelector
            modules={modules}
            selectedIds={selectedModuleIds}
            onToggle={handleToggleModule}
            onSelectAll={handleSelectAllModules}
            onDeselectAll={handleDeselectAllModules}
            totalTokens={totalTokens}
          />
          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              className="h-7 text-xs"
              onClick={() => { setEditingModule(null); setEditorOpen(true) }}
            >
              <Plus className="h-3 w-3 mr-1" />
              新建模块
            </Button>
            {modules.length === 0 && (
              <Button
                variant="ghost"
                size="sm"
                className="h-7 text-xs"
                onClick={() => seedMutation.mutate()}
                disabled={seedMutation.isPending}
              >
                {seedMutation.isPending && <Loader2 className="h-3 w-3 mr-1 animate-spin" />}
                <Download className="h-3 w-3 mr-1" />
                导入内置模块
              </Button>
            )}
            <Button
              variant="ghost"
              size="sm"
              className="h-7 text-xs"
              onClick={() => {
                const mod = modules.find((m) => selectedModuleIds.includes(m.id))
                if (mod) { setEditingModule(mod); setEditorOpen(true) }
              }}
              disabled={selectedModuleIds.length === 0}
            >
              <Settings2 className="h-3 w-3 mr-1" />
              编辑所选
            </Button>
          </div>
        </div>

        {/* ── Generate Button ── */}
        <Button
          onClick={handleGenerate}
          disabled={!canGenerate || isStreaming}
          className="w-full h-10"
        >
          {isStreaming ? (
            <>
              <Loader2 className="h-4 w-4 mr-2 animate-spin" />
              生成中...
            </>
          ) : (
            <>
              <Sparkles className="h-4 w-4 mr-2" />
              {mode === "original" ? "开始创作" : "开始二创"}
            </>
          )}
        </Button>

        {/* ── Results ── */}
        {versions.length > 0 && (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium">创作结果</span>
              <div className="flex items-center gap-2">
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 text-xs"
                  onClick={handleCopyResult}
                  disabled={!versions[activeVersionIndex]?.text || isStreaming}
                >
                  {copied ? (
                    <Check className="h-3 w-3 mr-1 text-green-400" />
                  ) : (
                    <Copy className="h-3 w-3 mr-1" />
                  )}
                  复制
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 text-xs"
                  onClick={handleGenerate}
                  disabled={isStreaming}
                >
                  <RefreshCw className="h-3 w-3 mr-1" />
                  重新生成
                </Button>
              </div>
            </div>

            <VersionTabs
              versions={versions}
              activeIndex={activeVersionIndex}
              onSelect={setActiveVersionIndex}
              isStreaming={isStreaming}
              streamingIndex={streamingVersionIndex}
            />
          </div>
        )}

        {/* ── Side-by-side comparison (recreate mode) ── */}
        {mode === "recreate" && sourceText && versions.length > 0 && !isStreaming && (
          <SideBySideComparison
            original={sourceText}
            rewritten={versions[activeVersionIndex]?.text ?? ""}
          />
        )}

        {/* ── History ── */}
        <CreationHistoryPanel onSelect={handleHistorySelect} />
      </div>

      {/* ── Module Editor Dialog ── */}
      <PromptModuleEditor
        module={editingModule}
        open={editorOpen}
        onClose={() => { setEditorOpen(false); setEditingModule(null) }}
      />
    </div>
  )
}
