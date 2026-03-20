import { useState, useCallback, useRef, useEffect } from "react"
import { Link, Upload, FileText, BookOpen, Search, X } from "lucide-react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Progress } from "@/components/ui/progress"
import { AutoResizeTextarea } from "@/components/creation/AutoResizeTextarea"
import { detectVideoUrl, MEDIA_ACCEPT_TYPES, parseExtractSSE } from "@/lib/extract-utils"
import { creationApi } from "@/lib/api"

interface SourceMaterialDialogProps {
  open: boolean
  promptName?: string
  onConfirm: (text: string, meta?: { platform?: string; filename?: string }) => void
  onCancel: () => void
}

type TabKey = "link" | "upload" | "paste" | "library"

const TABS: { key: TabKey; label: string; icon: typeof Link }[] = [
  { key: "link", label: "提取链接", icon: Link },
  { key: "upload", label: "上传文件", icon: Upload },
  { key: "paste", label: "粘贴原文", icon: FileText },
  { key: "library", label: "文案库", icon: BookOpen },
]

export function SourceMaterialDialog({ open, promptName, onConfirm, onCancel }: SourceMaterialDialogProps) {
  const [activeTab, setActiveTab] = useState<TabKey>("link")
  const [resultText, setResultText] = useState("")
  const [resultMeta, setResultMeta] = useState<{ platform?: string; filename?: string }>({})
  const [isExtracting, setIsExtracting] = useState(false)
  const [extractProgress, setExtractProgress] = useState(0)
  const [extractStatus, setExtractStatus] = useState("")
  const [previewExpanded, setPreviewExpanded] = useState(false)
  const [linkUrl, setLinkUrl] = useState("")
  const mediaFileRef = useRef<HTMLInputElement>(null)
  const [dragOver, setDragOver] = useState(false)
  const [pasteText, setPasteText] = useState("")
  const [categories, setCategories] = useState<any[]>([])
  const [contents, setContents] = useState<any[]>([])
  const [selectedCatId, setSelectedCatId] = useState<number | undefined>()
  const [searchQuery, setSearchQuery] = useState("")
  const [selectedContentId, setSelectedContentId] = useState<number | null>(null)

  useEffect(() => {
    if (open) {
      setActiveTab("link"); setResultText(""); setResultMeta({}); setIsExtracting(false)
      setExtractProgress(0); setExtractStatus(""); setPreviewExpanded(false)
      setLinkUrl(""); setPasteText(""); setSelectedContentId(null); setSearchQuery("")
      setSelectedCatId(undefined); setDragOver(false)
    }
  }, [open])

  useEffect(() => {
    if (activeTab !== "library" || !open) return
    creationApi.listContentCategories().then((r: any) => setCategories(r?.items ?? r ?? [])).catch(() => {})
  }, [activeTab, open])

  useEffect(() => {
    if (activeTab !== "library" || !open) return
    const p: any = {}
    if (selectedCatId) p.category_id = selectedCatId
    if (searchQuery) p.search = searchQuery
    creationApi.listContents(Object.keys(p).length ? p : undefined).then((r: any) => setContents(r?.items ?? r ?? [])).catch(() => {})
  }, [activeTab, open, selectedCatId, searchQuery])

  const handleExtractLink = useCallback(async () => {
    const url = linkUrl.trim()
    if (!url) return
    const detected = detectVideoUrl(url)
    if (!detected) return
    setIsExtracting(true); setExtractProgress(30); setExtractStatus("正在解析链接...")
    try {
      const ctrl = new AbortController()
      const t = setTimeout(() => ctrl.abort(), 180_000)
      const res = await fetch("/api/videos/resolve-share-link", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: detected.url }), signal: ctrl.signal,
      })
      clearTimeout(t)
      if (!res.ok) throw new Error("解析失败")
      setExtractProgress(70); setExtractStatus("正在提取文案...")
      const data = await res.json()
      const text = (data.transcript || "").trim() || (data.desc || "").trim()
      if (!text) throw new Error("未提取到文案")
      setResultText(text); setResultMeta({ platform: detected.platform.name })
      setExtractProgress(100); setExtractStatus("提取完成")
    } catch {
      setExtractStatus("提取失败，请重试")
    } finally {
      setTimeout(() => { setIsExtracting(false); setExtractProgress(0); setExtractStatus("") }, 800)
    }
  }, [linkUrl])

  const handleFileSelect = useCallback(async (file: File) => {
    if (file.size > 200 * 1024 * 1024) return
    setIsExtracting(true); setExtractProgress(0); setExtractStatus("正在上传文件...")
    try {
      const fd = new FormData(); fd.append("file", file)
      const res = await fetch("/api/creation/extract-file", { method: "POST", body: fd })
      let ok = false
      await parseExtractSSE(res,
        (p) => { setExtractProgress(p); setExtractStatus(p < 30 ? "正在准备文件..." : p < 50 ? "正在提取音频..." : p < 100 ? "正在语音识别..." : "识别完成") },
        (text, meta) => { setResultText(text); setResultMeta({ filename: meta?.filename || file.name }); ok = true },
        () => { setExtractStatus("提取失败") },
      )
      if (!ok) throw new Error("未识别到内容")
    } catch {
      setExtractStatus("提取失败，请重试")
    } finally {
      setTimeout(() => { setIsExtracting(false); setExtractProgress(0); setExtractStatus("") }, 800)
    }
  }, [])

  const handleMediaInputChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]; if (f) handleFileSelect(f); e.target.value = ""
  }, [handleFileSelect])

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault(); setDragOver(false)
    const f = e.dataTransfer.files[0]; if (f) handleFileSelect(f)
  }, [handleFileSelect])

  const handlePasteConfirm = useCallback(() => {
    const t = pasteText.trim(); if (t) { setResultText(t); setResultMeta({}) }
  }, [pasteText])

  const handleLibrarySelect = useCallback((item: any) => {
    setSelectedContentId(item.id)
    setResultText(item.content || "")
    setResultMeta({})
  }, [])

  const charCount = resultText.replace(/\s/g, "").length
  const previewText = previewExpanded ? resultText : resultText.slice(0, 200)

  return (
    <Dialog open={open} onOpenChange={(v) => { if (!v) onCancel() }}>
      <DialogContent
        className="max-w-2xl rounded-xl shadow-2xl p-0 gap-0"
        onInteractOutside={(e) => e.preventDefault()}
        onEscapeKeyDown={() => onCancel()}
      >
        {/* Header */}
        <DialogHeader className="px-6 pt-5 pb-3">
          <DialogTitle className="text-base font-semibold">
            获取素材
            {promptName && <span className="text-sm font-normal text-muted-foreground ml-2">— {promptName}</span>}
          </DialogTitle>
        </DialogHeader>

        {/* Segmented control tabs */}
        <div className="px-6 pb-3">
          <div className="flex gap-1 p-1 rounded-lg bg-muted/50">
            {TABS.map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                onClick={() => setActiveTab(key)}
                className={`flex-1 flex items-center justify-center gap-1.5 py-1.5 px-3 rounded-md text-xs font-medium transition-all ${
                  activeTab === key
                    ? "bg-primary/15 text-primary shadow-sm"
                    : "text-muted-foreground hover:text-foreground hover:bg-muted/80"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            ))}
          </div>
        </div>

        {/* Tab content */}
        <div className="px-6 min-h-[220px]">
          {/* Link tab */}
          {activeTab === "link" && (
            <div className="space-y-3">
              <p className="text-xs text-muted-foreground">粘贴抖音、小红书、B站等平台链接，自动提取文案</p>
              <div className="flex gap-2">
                <input
                  value={linkUrl}
                  onChange={(e) => setLinkUrl(e.target.value)}
                  placeholder="粘贴视频链接..."
                  className="flex-1 h-9 px-3 rounded-lg border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                  onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); handleExtractLink() } }}
                />
                <button
                  onClick={handleExtractLink}
                  disabled={!linkUrl.trim() || isExtracting}
                  className="h-9 px-4 rounded-lg bg-primary text-primary-foreground text-sm font-medium hover:bg-primary/90 disabled:opacity-50 transition-colors"
                >
                  提取
                </button>
              </div>
            </div>
          )}

          {/* Upload tab */}
          {activeTab === "upload" && (
            <div className="space-y-3">
              <p className="text-xs text-muted-foreground">上传音视频文件，自动语音识别提取文案</p>
              <div
                onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
                onDragLeave={() => setDragOver(false)}
                onDrop={handleDrop}
                onClick={() => mediaFileRef.current?.click()}
                className={`flex flex-col items-center justify-center gap-2 h-28 rounded-lg border-2 border-dashed cursor-pointer transition-colors ${
                  dragOver ? "border-primary bg-primary/5" : "border-muted-foreground/20 hover:border-primary/50 hover:bg-muted/30"
                }`}
              >
                <Upload className="h-6 w-6 text-muted-foreground" />
                <p className="text-sm text-muted-foreground">拖拽文件到此处，或点击选择</p>
                <p className="text-[10px] text-muted-foreground/60">支持 mp4/mp3/wav/mkv 等格式，最大 200MB</p>
              </div>
              <input ref={mediaFileRef} type="file" accept={MEDIA_ACCEPT_TYPES} onChange={handleMediaInputChange} className="hidden" />
            </div>
          )}

          {/* Paste tab */}
          {activeTab === "paste" && (
            <div className="space-y-3">
              <p className="text-xs text-muted-foreground">直接粘贴原始文案内容</p>
              <AutoResizeTextarea
                value={pasteText}
                onChange={setPasteText}
                placeholder="粘贴原文内容..."
                minHeight={100}
                maxHeight={200}
              />
              <div className="flex justify-end">
                <button
                  onClick={handlePasteConfirm}
                  disabled={!pasteText.trim()}
                  className="h-8 px-4 rounded-lg bg-primary text-primary-foreground text-xs font-medium hover:bg-primary/90 disabled:opacity-50 transition-colors"
                >
                  确认使用
                </button>
              </div>
            </div>
          )}

          {/* Library tab */}
          {activeTab === "library" && (
            <div className="space-y-3">
              <div className="flex gap-2">
                <div className="relative flex-1">
                  <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
                  <input
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="搜索文案..."
                    className="w-full h-8 pl-8 pr-3 rounded-lg border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                  />
                </div>
                <select
                  value={selectedCatId ?? ""}
                  onChange={(e) => setSelectedCatId(e.target.value ? Number(e.target.value) : undefined)}
                  className="h-8 px-2 rounded-lg border bg-card text-xs focus:outline-none focus:ring-1 focus:ring-primary"
                >
                  <option value="">全部分类</option>
                  {categories.map((c: any) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>
              <div className="max-h-[180px] overflow-y-auto space-y-1 rounded-lg border p-1">
                {contents.length === 0 ? (
                  <p className="text-xs text-muted-foreground text-center py-6">暂无文案</p>
                ) : (
                  contents.map((item: any) => (
                    <button
                      key={item.id}
                      onClick={() => handleLibrarySelect(item)}
                      className={`w-full text-left px-3 py-2 rounded-md text-sm transition-colors ${
                        selectedContentId === item.id
                          ? "bg-primary/10 border-l-2 border-primary"
                          : "hover:bg-muted/50"
                      }`}
                    >
                      <p className="font-medium text-xs truncate">{item.title || "无标题"}</p>
                      <p className="text-[11px] text-muted-foreground line-clamp-2 mt-0.5">{item.content}</p>
                    </button>
                  ))
                )}
              </div>
            </div>
          )}
        </div>

        {/* Extract progress */}
        {isExtracting && (
          <div className="px-6 py-2 space-y-1">
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>{extractStatus}</span>
              <span>{Math.round(extractProgress)}%</span>
            </div>
            <Progress value={extractProgress} className="h-1" />
          </div>
        )}

        {/* Result preview */}
        {resultText && (
          <div className="mx-6 mt-2 p-3 rounded-lg bg-muted/40 border">
            <div className="flex items-center justify-between mb-1">
              <span className="text-xs font-medium text-foreground">已获取素材</span>
              <div className="flex items-center gap-2">
                <span className="text-[10px] text-muted-foreground">{charCount} 字</span>
                <button onClick={() => { setResultText(""); setResultMeta({}) }} className="text-muted-foreground hover:text-foreground">
                  <X className="h-3 w-3" />
                </button>
              </div>
            </div>
            <p className="text-xs text-muted-foreground leading-relaxed whitespace-pre-wrap">
              {previewText}
              {resultText.length > 200 && !previewExpanded && "..."}
            </p>
            {resultText.length > 200 && (
              <button onClick={() => setPreviewExpanded(!previewExpanded)} className="text-[10px] text-primary mt-1">
                {previewExpanded ? "收起" : "展开全部"}
              </button>
            )}
          </div>
        )}

        {/* Footer */}
        <div className="flex justify-end gap-2 px-6 py-4">
          <button
            onClick={onCancel}
            className="h-9 px-4 rounded-lg border text-sm hover:bg-muted/50 transition-colors"
          >
            取消
          </button>
          <button
            onClick={() => onConfirm(resultText, resultMeta)}
            disabled={!resultText}
            className="h-9 px-5 rounded-lg bg-primary text-primary-foreground text-sm font-medium hover:bg-primary/90 disabled:opacity-40 transition-colors"
          >
            确认使用
          </button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
