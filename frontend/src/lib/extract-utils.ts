/**
 * 文案提取工具函数 — 平台检测 + URL提取 + SSE解析。
 */

export function extractUrl(text: string): string {
  const match = text.match(/https?:\/\/[^\s<>"']+/)
  return match ? match[0].replace(/[,.;:!?，。；：！？]+$/, "") : text.trim()
}

export function detectPlatform(url: string): { name: string; icon: string } | null {
  if (/douyin\.com|iesdouyin\.com/.test(url)) return { name: "抖音", icon: "🎵" }
  if (/xiaohongshu\.com|xhslink\.com|xhs\.cn/.test(url)) return { name: "小红书", icon: "📕" }
  if (/toutiao\.com|snssdk\.com|ixigua\.com|365yg\.com/.test(url)) return { name: "今日头条", icon: "📰" }
  if (/bilibili\.com|b23\.tv/.test(url)) return { name: "B站", icon: "📺" }
  if (/weixin\.qq\.com|mp\.weixin/.test(url)) return { name: "微信公众号", icon: "💬" }
  if (/weibo\.com|weibo\.cn/.test(url)) return { name: "微博", icon: "📣" }
  return null
}

/** 检测文本中是否包含已知视频平台链接 */
export function detectVideoUrl(text: string): { url: string; platform: { name: string; icon: string } } | null {
  const url = extractUrl(text)
  if (!url.startsWith("http")) return null
  const platform = detectPlatform(url)
  if (!platform) return null
  return { url, platform }
}

export const MEDIA_ACCEPT_TYPES = ".mp4,.mkv,.avi,.mov,.flv,.webm,.ts,.wmv,.wav,.mp3,.m4a,.flac,.ogg,.opus,.aac,.wma"

/** SSE解析（文件上传提取用） */
export async function parseExtractSSE(
  res: Response,
  onProgress: (p: number) => void,
  onExtracted: (text: string, meta: any) => void,
  onError: (msg: string) => void,
): Promise<void> {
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
