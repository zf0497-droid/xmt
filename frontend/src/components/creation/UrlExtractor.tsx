import { useState, useCallback, useRef } from "react"
import { Link, Loader2, ExternalLink, Upload } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Progress } from "@/components/ui/progress"

interface UrlExtractorProps {
  onExtracted: (text: string, meta?: { title?: string; platform?: string; filename?: string }) => void
  className?: string
}

function extractUrl(text: string): string {
  const match = text.match(/https?:\/\/[^\s<>"']+/)
  return match ? match[0].replace(/[,.;:!?，。；：！？]+$/, "") : text.trim()
}

function detectPlatform(url: string): { name: string; icon: string } | null {
  if (/douyin\.com|iesdouyin\.com/.test(url)) return { name: "抖音", icon: "🎵" }
  if (/xiaohongshu\.com|xhslink\.com|xhs\.cn/.test(url)) return { name: "小红书", icon: "📕" }
  if (/toutiao\.com|snssdk\.com|ixigua\.com|365yg\.com/.test(url)) return { name: "今日头条", icon: "📰" }
  if (/bilibili\.com|b23\.tv/.test(url)) return { name: "B站", icon: "📺" }
  if (/weixin\.qq\.com|mp\.weixin/.test(url)) return { name: "微信公众号", icon: "💬" }
  if (/weibo\.com|weibo\.cn/.test(url)) return { name: "微博", icon: "📣" }
  return null
}

const ACCEPT_TYPES = ".mp4,.mkv,.avi,.mov,.flv,.webm,.ts,.wmv,.wav,.mp3,.m4a,.flac,.ogg,.opus,.aac,.wma"

// SSE解析（文件上传用）
async function parseSSE(
  res: Response,
  onProgress: (p: number) => void,
  onExtracted: (text: string, meta: any) => void,
  onError: (msg: string) => void,
) {
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "请求失败" }))
    onError(err.detail || `HTTP ${res.status}`)
    return
  }

  const reader = res.body?.getReader()
  if (!reader) { onError("无法读取响应流"); return }

  const decoder = new TextDecoder()
  let buffer = ""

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
        if (eventType === "extract_progress") {
          onProgress(parsed.progress ?? 0)
        } else if (eventType === "extracted") {
          onExtracted(parsed.text ?? "", parsed.metadata ?? {})
        } else if (eventType === "error") {
          onError(parsed.message ?? "提取失败")
        }
      } catch {
        // skip
      }
    }
  }
}

export function UrlExtractor({ onExtracted, className = "" }: UrlExtractorProps) {
  const [url, setUrl] = useState("")
  const [isExtracting, setIsExtracting] = useState(false)
  const [progress, setProgress] = useState(0)
  const [statusText, setStatusText] = useState("")
  const [error, setError] = useState("")
  const [extractMode, setExtractMode] = useState<"url" | "file" | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  const platform = url ? detectPlatform(extractUrl(url)) : null

  // URL提取 — 复用系统已有的 resolve-share-link 接口
  const handleExtractUrl = useCallback(async () => {
    if (!url.trim()) return
    setIsExtracting(true)
    setProgress(30)
    setError("")
    setExtractMode("url")
    setStatusText("正在解析链接...")

    try {
      // 直接把分享文本传给后端，后端自动提取URL和视频ID
      const controller = new AbortController()
      const timer = setTimeout(() => controller.abort(), 180_000) // 3分钟超时

      const res = await fetch("/api/videos/resolve-share-link", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: url.trim() }),
        signal: controller.signal,
      })
      clearTimeout(timer)

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "解析失败" }))
        throw new Error(err.detail || `HTTP ${res.status}`)
      }

      setProgress(70)
      setStatusText("正在提取文案...")

      const data = await res.json()

      if (!data.success) {
        throw new Error(data.detail || "解析失败")
      }

      // transcript 是字幕/ASR转写的文案，desc 是视频描述
      const transcript = (data.transcript || "").trim()
      const desc = (data.desc || "").trim()
      const transcriptSource = data.transcript_source || ""
      const text = transcript || desc

      if (!text) {
        // 视频解析成功但未提取到文案，提示用户上传文件或手动输入
        throw new Error("视频已解析，但未提取到文案（可能被限流）。请尝试上传本地音视频文件进行语音识别，或手动输入原文。")
      }

      // 如果只提取到了视频描述（标题），提示用户
      if (transcriptSource === "desc") {
        setError("仅提取到视频标题，未能识别语音文案（可能被限流或视频无语音）。可尝试上传本地文件进行识别。")
      }

      setProgress(100)
      onExtracted(text, {
        platform: data.platform || "unknown",
        title: desc ? (desc.length > 30 ? desc.slice(0, 30) + "..." : desc) : undefined,
      })
    } catch (e: any) {
      if (e.name === "AbortError") {
        setError("请求超时，请稍后重试或上传本地文件进行识别")
      } else if (e.message === "Failed to fetch" || e.message === "请求失败") {
        setError("网络请求失败，请检查网络后重试")
      } else {
        setError(e.message)
      }
    } finally {
      setIsExtracting(false)
      setProgress(0)
      setStatusText("")
      setExtractMode(null)
    }
  }, [url, onExtracted])

  // 文件上传提取 — 上传到后端 → ffmpeg提取音频 → ASR识别
  const handleFileSelect = useCallback(async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    e.target.value = ""

    if (file.size > 200 * 1024 * 1024) {
      setError("文件大小不能超过200MB")
      return
    }

    setIsExtracting(true)
    setProgress(0)
    setError("")
    setExtractMode("file")
    setStatusText("正在上传文件...")

    try {
      const formData = new FormData()
      formData.append("file", file)

      const res = await fetch("/api/creation/extract-file", {
        method: "POST",
        body: formData,
      })

      let extracted = false
      await parseSSE(
        res,
        (p) => {
          setProgress(p)
          if (p < 30) setStatusText("正在准备文件...")
          else if (p < 50) setStatusText("正在提取音频...")
          else if (p < 100) setStatusText("正在语音识别...")
          else setStatusText("识别完成")
        },
        (text, meta) => {
          onExtracted(text, { filename: meta?.filename || file.name })
          extracted = true
        },
        (msg) => { throw new Error(msg) },
      )
      if (!extracted) throw new Error("未识别到内容")
    } catch (e: any) {
      setError(e.message)
    } finally {
      setIsExtracting(false)
      setProgress(0)
      setStatusText("")
      setExtractMode(null)
    }
  }, [onExtracted])

  return (
    <div className={`space-y-2 ${className}`}>
      <div className="flex items-center gap-2">
        {/* URL输入 */}
        <div className="relative flex-1">
          <Link className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <input
            type="text"
            value={url}
            onChange={(e) => { setUrl(e.target.value); setError("") }}
            placeholder="粘贴分享链接（支持抖音/小红书/头条）..."
            className="w-full h-9 pl-8 pr-3 rounded-md border bg-card text-sm placeholder:text-muted-foreground/50 focus:outline-none focus:ring-1 focus:ring-primary"
            disabled={isExtracting}
          />
          {platform && (
            <span className="absolute right-2.5 top-1/2 -translate-y-1/2 text-xs text-muted-foreground flex items-center gap-1">
              <span>{platform.icon}</span>
              {platform.name}
            </span>
          )}
        </div>

        {/* 提取按钮 */}
        <Button
          size="sm"
          onClick={handleExtractUrl}
          disabled={!url.trim() || isExtracting}
          className="h-9 px-4"
        >
          {isExtracting && extractMode === "url" ? (
            <>
              <Loader2 className="h-3.5 w-3.5 mr-1.5 animate-spin" />
              提取中
            </>
          ) : (
            <>
              <ExternalLink className="h-3.5 w-3.5 mr-1.5" />
              提取
            </>
          )}
        </Button>

        {/* 分隔线 */}
        <div className="h-5 w-px bg-border" />

        {/* 上传文件按钮 */}
        <Button
          size="sm"
          variant="outline"
          onClick={() => fileRef.current?.click()}
          disabled={isExtracting}
          className="h-9 px-4"
        >
          {isExtracting && extractMode === "file" ? (
            <>
              <Loader2 className="h-3.5 w-3.5 mr-1.5 animate-spin" />
              识别中
            </>
          ) : (
            <>
              <Upload className="h-3.5 w-3.5 mr-1.5" />
              上传文件
            </>
          )}
        </Button>
        <input
          ref={fileRef}
          type="file"
          accept={ACCEPT_TYPES}
          onChange={handleFileSelect}
          className="hidden"
        />
      </div>

      {/* 进度条+状态 */}
      {isExtracting && progress > 0 && (
        <div className="space-y-1">
          <Progress value={progress} className="h-1" />
          {statusText && (
            <p className="text-xs text-muted-foreground">{statusText}</p>
          )}
        </div>
      )}

      {error && (
        <p className="text-xs text-red-400">{error}</p>
      )}
    </div>
  )
}
