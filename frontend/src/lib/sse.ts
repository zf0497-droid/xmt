/**
 * 统一SSE消费器 — 解析Server-Sent Events流。
 */
export async function consumeSSE(
  response: Response,
  onEvent: (event: string, data: any) => void,
  onDone?: () => void,
  onError?: (msg: string) => void,
): Promise<void> {
  if (!response.ok) {
    const err = await response.json().catch(() => ({ detail: "请求失败" }))
    onError?.(err.detail || `HTTP ${response.status}`)
    return
  }

  const reader = response.body?.getReader()
  if (!reader) {
    onError?.("无法读取响应流")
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
    onDone?.()
  } catch (e: any) {
    onError?.(e.message || "流式读取失败")
  }
}
