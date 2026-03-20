const BASE = "/api"

const _RETRY_STATUSES = new Set([500, 502, 503])
const _RETRY_MESSAGES = ["database is locked", "系统繁忙"]
const _DEFAULT_TIMEOUT = 15_000
const _MAX_RETRIES = 2
const _RETRY_BASE_DELAY = 1000

function _isRetryable(status: number, message: string): boolean {
  if (_RETRY_STATUSES.has(status)) return true
  return _RETRY_MESSAGES.some((m) => message.includes(m))
}

interface RequestOptions extends RequestInit {
  timeout?: number
  retries?: number
}

async function request<T>(url: string, options?: RequestOptions): Promise<T> {
  const timeout = options?.timeout ?? _DEFAULT_TIMEOUT
  const maxRetries = options?.retries ?? _MAX_RETRIES
  let lastError: Error | null = null

  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), timeout)

    try {
      const { timeout: _t, retries: _r, ...fetchOpts } = options || {}
      const res = await fetch(`${BASE}${url}`, {
        headers: { "Content-Type": "application/json", ...fetchOpts?.headers },
        ...fetchOpts,
        signal: controller.signal,
      })
      clearTimeout(timer)

      if (!res.ok) {
        const error = await res.json().catch(() => ({ detail: res.statusText }))
        const msg = error.detail || `HTTP ${res.status}`
        if (attempt < maxRetries && _isRetryable(res.status, msg)) {
          lastError = new Error(msg)
          await new Promise((r) => setTimeout(r, _RETRY_BASE_DELAY * (attempt + 1)))
          continue
        }
        throw new Error(msg)
      }
      return res.json()
    } catch (e: any) {
      clearTimeout(timer)
      if (e.name === "AbortError") {
        lastError = new Error("请求超时，请稍后重试")
        if (attempt < maxRetries) {
          await new Promise((r) => setTimeout(r, _RETRY_BASE_DELAY * (attempt + 1)))
          continue
        }
        throw lastError
      }
      throw e
    }
  }
  throw lastError || new Error("请求失败")
}

// Authors
export const authorsApi = {
  list: (params?: Record<string, string | number | boolean>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/authors${qs}`)
  },
  get: (id: number) => request<any>(`/authors/${id}`),
  create: (data: { url: string; group_name?: string; check_interval_minutes?: number }) =>
    request<any>("/authors", { method: "POST", body: JSON.stringify(data) }),
  update: (id: number, data: any) =>
    request<any>(`/authors/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  delete: (id: number) =>
    request<any>(`/authors/${id}`, { method: "DELETE" }),
  refresh: (id: number) =>
    request<any>(`/authors/${id}/refresh`, { method: "POST" }),
  groups: () => request<any>("/authors/groups"),
  clearAll: () => request<any>("/authors/clear-all", { method: "DELETE", timeout: 60_000 }),
  getSearchAppearances: (secUid: string) =>
    request<any>(`/discovery/discovered-authors/${secUid}`),
  compare: (authorIds: number[]) =>
    request<any>("/authors/compare", { method: "POST", body: JSON.stringify(authorIds) }),
}

// Videos
export const videosApi = {
  list: (params?: Record<string, string | number | boolean>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params)
        .filter(([_, v]) => v !== undefined && v !== "")
        .map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/videos${qs}`)
  },
  get: (id: number) => request<any>(`/videos/${id}`),
  metrics: (id: number) => request<any>(`/videos/${id}/metrics`),
  extractTranscript: (id: number) =>
    request<any>(`/videos/${id}/extract-transcript`, { method: "POST" }),
  transcriptStatus: (id: number, taskId?: string) =>
    request<any>(`/videos/${id}/transcript-status${taskId ? `?task_id=${encodeURIComponent(taskId)}` : ""}`),
  download: (id: number) =>
    request<any>(`/videos/${id}/download`, { method: "POST" }),
  batchExtract: (ids: number[]) =>
    request<any>("/videos/batch-extract", { method: "POST", body: JSON.stringify(ids) }),
  batchDownload: (ids: number[]) =>
    request<any>("/videos/batch-download", { method: "POST", body: JSON.stringify(ids) }),
  updateMonitor: (id: number, data: { independent_monitor?: boolean; monitor_interval_minutes?: number }) =>
    request<any>(`/videos/${id}/monitor`, { method: "PUT", body: JSON.stringify(data) }),
  refresh: (id: number) =>
    request<any>(`/videos/${id}/refresh`, { method: "POST" }),
  streamUrl: (id: number) => `/api/videos/${id}/stream`,
  saveUrl: (id: number) => `/api/videos/${id}/save`,
  importFromSearch: (data: {
    aweme_id: string; desc?: string; cover_url?: string; video_url?: string; duration?: number;
    author_sec_uid?: string; author_nickname?: string; author_avatar_url?: string; author_follower_count?: number;
    digg_count?: number; comment_count?: number; share_count?: number; collect_count?: number; play_count?: number;
    publish_time?: number;
  }) => request<any>("/videos/import-from-search", { method: "POST", body: JSON.stringify(data), timeout: 30_000 }),
  resolveShareLink: (text: string) =>
    request<any>("/videos/resolve-share-link", { method: "POST", body: JSON.stringify({ text }) }),
  clearAll: () => request<any>("/videos/clear-all", { method: "DELETE" }),
}

// Analytics
export const analyticsApi = {
  overview: () => request<any>("/analytics/overview"),
  viralRanking: (params?: Record<string, string | number>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/analytics/viral-ranking${qs}`)
  },
  trends: (days?: number) => request<any>(`/analytics/trends${days ? `?days=${days}` : ""}`),
  authorRanking: (limit?: number) => request<any>(`/analytics/author-ranking${limit ? `?limit=${limit}` : ""}`),
  potentialRanking: (params?: Record<string, string | number>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/analytics/potential-ranking${qs}`)
  },
  recalculate: () => request<any>("/analytics/recalculate", { method: "POST" }),
}

// Viral Config
export const viralConfigApi = {
  getGlobal: () => request<any>("/viral-config/global"),
  updateGlobal: (data: any) =>
    request<any>("/viral-config/global", { method: "PUT", body: JSON.stringify(data) }),
  getAuthor: (authorId: number) => request<any>(`/viral-config/author/${authorId}`),
  updateAuthor: (authorId: number, data: any) =>
    request<any>(`/viral-config/author/${authorId}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteAuthor: (authorId: number) =>
    request<any>(`/viral-config/author/${authorId}`, { method: "DELETE" }),
}

// Topics (选题工作台)
export const topicsApi = {
  list: (params?: Record<string, string | number>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/topics${qs}`)
  },
  stats: () => request<any>("/topics/stats"),
  get: (id: number) => request<any>(`/topics/${id}`),
  create: (data: any) =>
    request<any>("/topics", { method: "POST", body: JSON.stringify(data) }),
  update: (id: number, data: any) =>
    request<any>(`/topics/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  delete: (id: number) =>
    request<any>(`/topics/${id}`, { method: "DELETE" }),
  getByVideo: (videoId: number) => request<any>(`/topics/by-video/${videoId}`),
  quick: (videoId: number, data: any) =>
    request<any>(`/topics/quick/${videoId}`, { method: "POST", body: JSON.stringify(data) }),
  operators: () => request<any>("/topics/operators"),
  tags: () => request<any>("/topics/tags"),
}

// Notifications
export const notificationsApi = {
  list: (params?: Record<string, string | number | boolean>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/notifications${qs}`)
  },
  unreadCount: () => request<any>("/notifications/unread-count"),
  markRead: (id: number) =>
    request<any>(`/notifications/${id}/read`, { method: "PUT" }),
  markAllRead: (type?: string) =>
    request<any>(`/notifications/read-all${type ? `?type=${type}` : ""}`, { method: "PUT" }),
  delete: (id: number) =>
    request<any>(`/notifications/${id}`, { method: "DELETE" }),
  clear: (type?: string) =>
    request<any>(`/notifications${type ? `?type=${type}` : ""}`, { method: "DELETE" }),
}

// Settings
export const settingsApi = {
  get: () => request<any>("/settings"),
  update: (data: any) => request<any>("/settings", { method: "PUT", body: JSON.stringify(data) }),
  cookieStatus: () => request<any>("/settings/cookie-status"),
  cookieSearchTest: () => request<any>("/settings/cookie-search-test"),
  cookiePool: () => request<any>("/settings/cookie-pool"),
  addCookieToPool: (data: { label: string; cookie?: string; phone?: string; priority?: number }) =>
    request<any>("/settings/cookie-pool", {
      method: "POST",
      body: JSON.stringify({
        label: data.label,
        cookie: data.cookie || "",
        phone: data.phone || "",
        priority: data.priority || 0,
      }),
    }),
  updateCookieInPool: (id: number, data: { label?: string; cookie?: string; phone?: string; is_active?: boolean; priority?: number }) =>
    request<any>(`/settings/cookie-pool/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  deleteCookieFromPool: (id: number) =>
    request<any>(`/settings/cookie-pool/${id}`, { method: "DELETE" }),
  resetCookiePool: () =>
    request<any>("/settings/cookie-pool/reset", { method: "POST" }),
  updateCookie: (cookie: string) =>
    request<any>("/settings/cookie", { method: "POST", body: JSON.stringify({ cookie }) }),
  guestCookieStatus: () => request<any>("/settings/guest-cookie-status"),
  guestCookieRefresh: () => request<any>("/settings/guest-cookie-refresh", { method: "POST" }),
  getAutoPipeline: () => request<any>("/settings/auto-pipeline"),
  updateAutoPipeline: (data: { auto_enabled?: boolean; auto_interval_minutes?: number; auto_stages?: number[]; auto_author_filter?: string }) =>
    request<any>("/settings/auto-pipeline", { method: "PUT", body: JSON.stringify(data) }),
  testProxy: () => request<any>("/settings/test-proxy", { method: "POST" }),
  // LLM Providers CRUD (two-level: provider → models)
  listLlmProviders: () => request<any>("/settings/llm-providers"),
  createLlmProvider: (data: { name: string; protocol: string; api_key: string; base_url?: string }) =>
    request<any>("/settings/llm-providers", { method: "POST", body: JSON.stringify(data) }),
  updateLlmProvider: (id: string, data: { name?: string; protocol?: string; api_key?: string; base_url?: string; new_id?: string }) =>
    request<any>(`/settings/llm-providers/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteLlmProvider: (id: string) =>
    request<any>(`/settings/llm-providers/${encodeURIComponent(id)}`, { method: "DELETE" }),
  // Model-level CRUD
  addModelToProvider: (providerId: string, data: { name: string; model: string; service_type?: string }) =>
    request<any>(`/settings/llm-providers/${encodeURIComponent(providerId)}/models`, { method: "POST", body: JSON.stringify(data) }),
  updateModel: (providerId: string, modelId: string, data: { name?: string; model?: string; service_type?: string }) =>
    request<any>(`/settings/llm-providers/${encodeURIComponent(providerId)}/models/${encodeURIComponent(modelId)}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteModel: (providerId: string, modelId: string) =>
    request<any>(`/settings/llm-providers/${encodeURIComponent(providerId)}/models/${encodeURIComponent(modelId)}`, { method: "DELETE" }),
  testLlm: (modelId?: string) => request<any>(modelId ? `/settings/test-llm?model_id=${encodeURIComponent(modelId)}` : "/settings/test-llm", { method: "POST" }),
  testLlmAdhoc: (data: { protocol: string; api_key: string; base_url?: string; model: string; service_type?: string }) =>
    request<any>("/settings/test-llm-adhoc", { method: "POST", body: JSON.stringify(data) }),
  testMinimax: () => request<any>("/settings/test-minimax", { method: "POST" }),
  testLocalTts: (engine: string) => request<any>(`/settings/test-local-tts?engine=${encodeURIComponent(engine)}`, { method: "POST", timeout: 60_000 }),
  localTtsStatus: () => request<any>("/settings/local-tts/status"),
  startLocalTts: (engine: string = "all") => request<any>(`/settings/local-tts/start?engine=${encodeURIComponent(engine)}`, { method: "POST", timeout: 120_000 }),
  stopLocalTts: (engine: string = "all") => request<any>(`/settings/local-tts/stop?engine=${encodeURIComponent(engine)}`, { method: "POST", timeout: 30_000 }),
  startLocalTtsAutoInstall: () => request<any>("/settings/local-tts/auto-install", { method: "POST", timeout: 30_000 }),
  localTtsInstallStatus: () => request<any>("/settings/local-tts/install-status"),
}

// Prompt Templates
export const promptsApi = {
  list: () => request<any>("/prompts"),
  get: (taskType: string) => request<any>(`/prompts/${taskType}`),
  update: (taskType: string, data: any) =>
    request<any>(`/prompts/${taskType}`, { method: "PUT", body: JSON.stringify(data) }),
  reset: (taskType: string) =>
    request<any>(`/prompts/${taskType}/reset`, { method: "POST" }),
}

// Discovery
export const discoveryApi = {
  search: (params: {
    keyword: string
    search_type?: string
    sort_type?: number
    publish_time?: number
    duration?: number
    count?: number
    offset?: number
  }) => {
    const qs = new URLSearchParams(
      Object.entries(params)
        .filter(([_, v]) => v !== undefined && v !== "")
        .map(([k, v]) => [k, String(v)])
    ).toString()
    return request<any>(`/discovery/search?${qs}`)
  },
  /**
   * Stream search results via SSE. Calls the callback for each page of results.
   * Returns an AbortController that can be used to cancel the stream.
   */
  searchStream: (
    params: {
      keyword: string
      search_type?: string
      sort_type?: number
      publish_time?: number
      duration?: number
      count?: number
      offset?: number
    },
    callbacks: {
      onPage: (data: { page: number; items: any[]; total_so_far: number; has_more: boolean; cursor: number }) => void
      onDone: (data: { done: boolean; total: number }) => void
      onError: (error: string) => void
      onSorted?: (data: { total: number; top: any[] }) => void
      onProgress?: (data: { step: number; total_steps: number; label: string; status: string; current?: number; total?: number }) => void
      onHooksStarted?: (data: { task_id: string }) => void
      onPostDone?: () => void
      onCookieExpired?: (data: { cookie_expired: boolean; message: string }) => void
      onCaptchaRequired?: (data: { captcha_required: boolean; message: string; cookie_id?: number; phone?: string }) => void
    },
  ): AbortController => {
    const qs = new URLSearchParams(
      Object.entries(params)
        .filter(([_, v]) => v !== undefined && v !== "")
        .map(([k, v]) => [k, String(v)])
    ).toString()

    const controller = new AbortController()

    fetch(`${BASE}/discovery/search/stream?${qs}`, {
      signal: controller.signal,
      headers: { Accept: "text/event-stream" },
    })
      .then(async (response) => {
        if (!response.ok) {
          if (response.status === 429) {
            try {
              const body = await response.json()
              callbacks.onError(body.detail || "搜索冷却中，请稍后再试")
            } catch {
              callbacks.onError("搜索冷却中，请稍后再试")
            }
          } else {
            callbacks.onError(`HTTP ${response.status}`)
          }
          return
        }
        const reader = response.body?.getReader()
        if (!reader) {
          callbacks.onError("No readable stream")
          return
        }

        const decoder = new TextDecoder()
        let buffer = ""

        while (true) {
          const { done, value } = await reader.read()
          if (done) break

          buffer += decoder.decode(value, { stream: true })

          // Parse SSE events from buffer
          const lines = buffer.split("\n")
          buffer = lines.pop() || "" // keep incomplete line in buffer

          let currentEvent = ""
          let currentData = ""

          for (const line of lines) {
            if (line.startsWith("event: ")) {
              currentEvent = line.slice(7).trim()
            } else if (line.startsWith("data: ")) {
              currentData = line.slice(6)
            } else if (line === "" && currentEvent && currentData) {
              // End of SSE event
              try {
                const parsed = JSON.parse(currentData)
                if (currentEvent === "page") {
                  callbacks.onPage(parsed)
                } else if (currentEvent === "done") {
                  callbacks.onDone(parsed)
                } else if (currentEvent === "error") {
                  callbacks.onError(parsed.error || "Unknown error")
                } else if (currentEvent === "sorted") {
                  callbacks.onSorted?.(parsed)
                } else if (currentEvent === "progress") {
                  callbacks.onProgress?.(parsed)
                } else if (currentEvent === "hooks_started") {
                  callbacks.onHooksStarted?.(parsed)
                } else if (currentEvent === "post_done") {
                  callbacks.onPostDone?.()
                } else if (currentEvent === "cookie_expired") {
                  callbacks.onCookieExpired?.(parsed)
                } else if (currentEvent === "captcha_required") {
                  callbacks.onCaptchaRequired?.(parsed)
                } else if (currentEvent === "info") {
                  // Info events (e.g., Playwright fallback) — show as toast
                  if (typeof window !== "undefined") {
                    import("sonner").then(m => m.toast.info(parsed.message || ""))
                  }
                }
              } catch (e) {
                console.warn("SSE parse error:", e)
              }
              currentEvent = ""
              currentData = ""
            }
          }
        }
      })
      .catch((err) => {
        if (err.name !== "AbortError") {
          callbacks.onError(err.message || "Stream failed")
        }
      })

    return controller
  },
  /**
   * Launch captcha verification via headed browser.
   * Returns an AbortController. Calls onStatus for each status update.
   */
  captchaVerifyStream: (
    keyword: string,
    callbacks: {
      onStatus: (data: {
        status: string
        message?: string
        cookies_saved?: boolean
        cookie_id?: number
        // Search result fields (when status === "search_results" / "search_done")
        page?: number
        items?: any[]
        total_so_far?: number
        total?: number
        has_more?: boolean
      }) => void
      onDone: () => void
      onError: (error: string) => void
    },
    options?: { cookie_id?: number; phone?: string; label?: string },
  ): AbortController => {
    const controller = new AbortController()
    const params = new URLSearchParams({ keyword })
    if (options?.cookie_id) params.set("cookie_id", String(options.cookie_id))
    if (options?.phone) params.set("phone", options.phone)
    if (options?.label) params.set("label", options.label)
    fetch(`${BASE}/discovery/captcha-verify?${params.toString()}`, {
      method: "POST",
      signal: controller.signal,
      headers: { Accept: "text/event-stream" },
    })
      .then(async (response) => {
        if (!response.ok) {
          callbacks.onError(`HTTP ${response.status}`)
          return
        }
        const reader = response.body?.getReader()
        if (!reader) {
          callbacks.onError("No stream")
          return
        }
        const decoder = new TextDecoder()
        let buffer = ""
        while (true) {
          const { done, value } = await reader.read()
          if (done) break
          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split("\n")
          buffer = lines.pop() || ""
          let currentEvent = ""
          let currentData = ""
          for (const line of lines) {
            if (line.startsWith("event: ")) {
              currentEvent = line.slice(7).trim()
            } else if (line.startsWith("data: ")) {
              currentData = line.slice(6)
            } else if (line === "" && currentEvent && currentData) {
              try {
                const parsed = JSON.parse(currentData)
                if (currentEvent === "status") {
                  callbacks.onStatus(parsed)
                } else if (currentEvent === "done") {
                  callbacks.onDone()
                }
              } catch (e) {
                console.warn("SSE parse error:", e)
              }
              currentEvent = ""
              currentData = ""
            }
          }
        }
        callbacks.onDone()
      })
      .catch((err) => {
        if (err.name !== "AbortError") {
          callbacks.onError(err.message || "Verification failed")
        }
      })
    return controller
  },
  captchaVerifyStatus: () => request<any>("/discovery/captcha-verify/status"),
  addAuthor: (secUid: string, groupName?: string, hints?: { nickname?: string; avatar_url?: string; signature?: string; follower_count?: number; unique_id?: string }) =>
    request<any>("/discovery/add-author", { method: "POST", body: JSON.stringify({ sec_uid: secUid, group_name: groupName || "", ...hints }) }),
  addVideoAuthor: (secUid: string, groupName?: string, hints?: { nickname?: string; avatar_url?: string; follower_count?: number }) =>
    request<any>("/discovery/add-video-author", { method: "POST", body: JSON.stringify({ sec_uid: secUid, group_name: groupName || "", ...hints }) }),
  removeAuthor: (secUid: string) =>
    request<any>("/discovery/remove-author", { method: "POST", body: JSON.stringify({ sec_uid: secUid }) }),
  recommendedKeywords: () => request<any>("/discovery/recommended-keywords"),
  searchSuggestions: (keyword: string) => request<any>(`/discovery/search-suggestions?keyword=${encodeURIComponent(keyword)}`),
  seoKeywords: (keyword?: string) => request<any>(`/discovery/seo-keywords${keyword ? `?keyword=${encodeURIComponent(keyword)}` : ""}`),
  searchCooldown: () => request<{ remaining: number; cooldown: number }>("/discovery/search/cooldown"),

  // Keyword management
  listKeywords: () => request<any>("/discovery/keywords"),
  addKeyword: (data: { keyword: string; search_type?: string; is_active?: boolean; schedule_minutes?: number; search_publish_days?: number }) =>
    request<any>("/discovery/keywords", { method: "POST", body: JSON.stringify(data) }),
  updateKeyword: (id: number, data: { keyword: string; search_type?: string; is_active?: boolean; schedule_minutes?: number; search_publish_days?: number }) =>
    request<any>(`/discovery/keywords/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteKeyword: (id: number) =>
    request<any>(`/discovery/keywords/${id}`, { method: "DELETE" }),
  keywordHistory: (id: number) => request<any>(`/discovery/keywords/${id}/history`),
  keywordTrends: (id: number) => request<any>(`/discovery/keywords/${id}/trends`),

  // Discovered authors
  listDiscoveredAuthors: (params?: Record<string, string | number>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([_, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/discovery/discovered-authors${qs}`)
  },
  getDiscoveredAuthor: (secUid: string) => request<any>(`/discovery/discovered-authors/${secUid}`),
  // LLM Keyword Generation
  generateKeywords: (data: { auto_add?: boolean; max_keywords?: number }) =>
    request<any>("/discovery/generate-keywords", { method: "POST", body: JSON.stringify(data) }),

  // AI Batch Filter Authors (Two-Level Filtering)
  batchFilterAuthors: (data: { sec_uids?: string[]; force?: boolean }) =>
    request<any>("/discovery/batch-filter-authors", { method: "POST", body: JSON.stringify(data) }),

  // Manual evaluation for selected authors
  classifyAuthors: (data: { sec_uids: string[]; force?: boolean }) =>
    request<any>("/discovery/classify-authors", { method: "POST", body: JSON.stringify(data) }),

  // Type-Specific Scoring
  scoreByType: (data: { sec_uids?: string[]; force?: boolean }) =>
    request<any>("/discovery/score-by-type", { method: "POST", body: JSON.stringify(data) }),

  // Batch counts (for confirmation dialog)
  getBatchCounts: () => request<any>("/discovery/batch-counts"),

  // Task progress
  getTaskProgress: (taskId: string) => request<any>(`/discovery/task-progress/${taskId}`),
  listTaskProgress: () => request<any>("/discovery/task-progress"),

  // Clear all discovered authors
  clearAllAuthors: () => request<any>("/discovery/clear-all-authors", { method: "DELETE", timeout: 60_000 }),

  // Trend Analysis
  getAuthorTrend: (secUid: string, windowDays?: number) => {
    const qs = windowDays ? `?window_days=${windowDays}` : ""
    return request<any>(`/discovery/author-trend/${secUid}${qs}`)
  },

  // Discovery Channels
  competitorDiscover: (secUids: string[]) =>
    request<any>("/discovery/competitor-discover", { method: "POST", body: JSON.stringify({ sec_uids: secUids }) }),

  similarAuthorDiscover: (secUid: string) =>
    request<any>("/discovery/similar-author-discover", { method: "POST", body: JSON.stringify({ sec_uid: secUid }) }),

  hashtagDiscover: (hashtags: string[]) =>
    request<any>("/discovery/hashtag-discover", { method: "POST", body: JSON.stringify({ hashtags }) }),
}

// Analysis
export const analysisApi = {
  analyzeVideo: (videoId: number) =>
    request<any>(`/analysis/video/${videoId}`, { method: "POST" }),
  getVideoAnalysis: (videoId: number) =>
    request<any>(`/analysis/video/${videoId}`),
  analyzeAuthorStrategy: (authorId: number) =>
    request<any>(`/analysis/author/${authorId}/strategy`, { method: "POST" }),
  analyzeViralPatterns: (videoIds: number[]) =>
    request<any>("/analysis/viral-patterns", { method: "POST", body: JSON.stringify({ video_ids: videoIds }) }),
  // Phase 1.1: Content Classification
  classifyVideo: (videoId: number) =>
    request<any>(`/analysis/classify/${videoId}`, { method: "POST" }),
  batchClassify: (videoIds: number[]) =>
    request<any>("/analysis/classify/batch", { method: "POST", body: JSON.stringify({ video_ids: videoIds }) }),
  // Phase 1.2: Framework Analysis
  analyzeFramework: (videoId: number) =>
    request<any>(`/analysis/framework/${videoId}`, { method: "POST" }),
  getFrameworkAnalysis: (videoId: number) =>
    request<any>(`/analysis/framework/${videoId}`),
  // LLM 4-Dimensional Quality Evaluation
  evaluateQuality: (videoId: number) =>
    request<any>(`/analysis/quality/${videoId}`, { method: "POST" }),
  // LLM Comment Intent Analysis
  analyzeIntentComments: (videoId: number) =>
    request<any>(`/analysis/intent-comments/${videoId}`, { method: "POST" }),
}

// Comments
export const commentsApi = {
  list: (videoId: number, refresh?: boolean) =>
    request<any>(`/videos/${videoId}/comments${refresh ? '?refresh=true' : ''}`),
}

// Viral Asset Library (Phase 1.5)
export const libraryApi = {
  list: (params?: Record<string, string | number | boolean>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([_, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/library/assets${qs}`)
  },
  get: (id: number) => request<any>(`/library/assets/${id}`),
  collectVideo: (data: { video_id: number; collection_id?: number; notes?: string; tags?: string[] }) =>
    request<any>("/library/collect/video", { method: "POST", body: JSON.stringify(data) }),
  batchCollect: (data: { video_ids: number[]; collection_id?: number; tags?: string[] }) =>
    request<any>("/library/collect/batch", { method: "POST", body: JSON.stringify(data) }),
  collectExternal: (data: any) =>
    request<any>("/library/collect/external", { method: "POST", body: JSON.stringify(data) }),
  collectSearchItem: (data: {
    aweme_id: string; desc?: string; cover_url?: string; duration?: number;
    author_nickname?: string; author_sec_uid?: string; author_avatar_url?: string; author_follower_count?: number;
    digg_count?: number; comment_count?: number; share_count?: number; collect_count?: number; play_count?: number;
    notes?: string; tags?: string[]; collection_id?: number;
  }) => request<any>("/library/collect/search-item", { method: "POST", body: JSON.stringify(data) }),
  autoCollect: (data: { viral_score_threshold?: number; limit?: number }) =>
    request<any>("/library/collect/auto", { method: "POST", body: JSON.stringify(data) }),
  update: (id: number, data: any) =>
    request<any>(`/library/assets/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  delete: (id: number) =>
    request<any>(`/library/assets/${id}`, { method: "DELETE" }),
  logUsage: (id: number, data: { usage_type: string; context?: string }) =>
    request<any>(`/library/assets/${id}/usage`, { method: "POST", body: JSON.stringify(data) }),
  collections: () => request<any>("/library/collections"),
  createCollection: (data: { name: string; description?: string; parent_id?: number }) =>
    request<any>("/library/collections", { method: "POST", body: JSON.stringify(data) }),
  deleteCollection: (id: number) =>
    request<any>(`/library/collections/${id}`, { method: "DELETE" }),
  tags: () => request<any>("/library/tags"),
  stats: () => request<any>("/library/stats"),
  clearAll: () => request<any>("/library/clear-all", { method: "DELETE", timeout: 60_000 }),
}

// Creation
// Company Profile
export const companyApi = {
  getProfile: () => request<any>("/company/profile"),
  updateProfile: (data: any) =>
    request<any>("/company/profile", { method: "PUT", body: JSON.stringify(data) }),
  getProfileContext: () => request<any>("/company/profile/context"),
}

// Creation Engine (Phase 2 — four modes)
export const creationApi = {
  // Creation calls can run longer than normal CRUD requests.
  _slowOpts: { timeout: 180_000, retries: 0 } as const,
  // Legacy
  generateBrief: (videoIds: number[], instruction?: string) =>
    request<any>("/creation/brief", {
      method: "POST",
      body: JSON.stringify({ video_ids: videoIds, instruction: instruction || "" }),
      ...creationApi._slowOpts,
    }),
  // Mode A: Rewrite
  rewrite: (videoId: number, instruction?: string, parentId?: number, targetWordCount?: number) =>
    request<any>(`/creation/rewrite/${videoId}`, {
      method: "POST",
      body: JSON.stringify({ instruction: instruction || "", parent_id: parentId, target_word_count: targetWordCount || 0 }),
      ...creationApi._slowOpts,
    }),
  // Mode A2: Rewrite from raw text
  rewriteText: (text: string, instruction?: string, parentId?: number, targetWordCount?: number) =>
    request<any>("/creation/rewrite-text", {
      method: "POST",
      body: JSON.stringify({ text, instruction: instruction || "", parent_id: parentId, target_word_count: targetWordCount || 0 }),
      ...creationApi._slowOpts,
    }),
  // Mode B: Template
  createFromTemplate: (videoIds: number[], instruction?: string, parentId?: number, targetWordCount?: number) =>
    request<any>("/creation/template", {
      method: "POST",
      body: JSON.stringify({ video_ids: videoIds, instruction: instruction || "", parent_id: parentId, target_word_count: targetWordCount || 0 }),
      ...creationApi._slowOpts,
    }),
  // Mode C: Original
  createOriginal: (topicDirection: string, frameworkType?: string, instruction?: string, parentId?: number, targetWordCount?: number) =>
    request<any>("/creation/original", {
      method: "POST",
      body: JSON.stringify({ topic_direction: topicDirection, framework_type: frameworkType || "", instruction: instruction || "", parent_id: parentId, target_word_count: targetWordCount || 0 }),
      ...creationApi._slowOpts,
    }),
  // Mode D: Auto Learn
  autoLearn: (authorIds: number[], instruction?: string, parentId?: number, targetWordCount?: number) =>
    request<any>("/creation/auto-learn", {
      method: "POST",
      body: JSON.stringify({ author_ids: authorIds, instruction: instruction || "", parent_id: parentId, target_word_count: targetWordCount || 0 }),
      ...creationApi._slowOpts,
    }),
  // Recreate
  recreate: (recordId: number, additionalInstruction?: string) =>
    request<any>(`/creation/records/${recordId}/recreate`, {
      method: "POST",
      body: JSON.stringify({ additional_instruction: additionalInstruction || "" }),
      ...creationApi._slowOpts,
    }),
  // Records CRUD
  listRecords: (params?: Record<string, string | number | boolean>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([_, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/creation/records${qs}`)
  },
  getRecord: (id: number) => request<any>(`/creation/records/${id}`),
  updateRecord: (id: number, data: any) =>
    request<any>(`/creation/records/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteRecord: (id: number) =>
    request<any>(`/creation/records/${id}`, { method: "DELETE" }),
  getVersions: (id: number) => request<any>(`/creation/records/${id}/versions`),
  clearAllRecords: () => request<any>("/creation/records/clear-all", { method: "DELETE" }),

  // ── Extract (SSE) ──
  extractStream: (url: string) =>
    fetch("/api/creation/extract", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    }),
  extractFileStream: (file: File) => {
    const formData = new FormData()
    formData.append("file", file)
    return fetch("/api/creation/extract-file", {
      method: "POST",
      body: formData,
    })
  },

  // ── Token counting ──
  countTokens: (data: { texts: string[] }) =>
    request<any>("/creation/count-tokens", { method: "POST", body: JSON.stringify(data) }),

  // ── Models ──
  getModels: () => request<any>("/creation/models"),

  // ── Tasks / History ──
  listTasks: () => request<any>("/creation/tasks"),
  getTask: (id: number) => request<any>(`/creation/tasks/${id}`),
  deleteTask: (id: number) =>
    request<any>(`/creation/tasks/${id}`, { method: "DELETE" }),

  // ── Prompts ──
  listPrompts: () => request<any>("/creation/prompts"),
  createPrompt: (data: any) =>
    request<any>("/creation/prompts", { method: "POST", body: JSON.stringify(data) }),
  updatePrompt: (id: number, data: any) =>
    request<any>(`/creation/prompts/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deletePrompt: (id: number) =>
    request<any>(`/creation/prompts/${id}`, { method: "DELETE" }),
  clonePrompt: (id: number) =>
    request<any>(`/creation/prompts/${id}/clone`, { method: "POST" }),
  seedPrompts: () =>
    request<any>("/creation/prompts/seed", { method: "POST" }),
  reorderPrompts: (ids: number[]) =>
    request<any>("/creation/prompts/reorder", { method: "POST", body: JSON.stringify({ ids }) }),

  // ── Prompt Modules ──
  getPromptModules: (promptId: number) =>
    request<any>(`/creation/prompts/${promptId}/modules`),
  createPromptModule: (promptId: number, data: any) =>
    request<any>(`/creation/prompts/${promptId}/modules`, { method: "POST", body: JSON.stringify(data) }),
  updatePromptModule: (promptId: number, moduleId: number, data: any) =>
    request<any>(`/creation/prompts/${promptId}/modules/${moduleId}`, { method: "PUT", body: JSON.stringify(data) }),
  deletePromptModule: (promptId: number, moduleId: number) =>
    request<any>(`/creation/prompts/${promptId}/modules/${moduleId}`, { method: "DELETE" }),
  reorderPromptModules: (promptId: number, ids: number[]) =>
    request<any>(`/creation/prompts/${promptId}/modules/reorder`, { method: "POST", body: JSON.stringify({ ids }) }),

  // Backward compat aliases
  listTemplates: () => request<any>("/creation/prompts"),
  createTemplate: (data: any) =>
    request<any>("/creation/prompts", { method: "POST", body: JSON.stringify(data) }),
  updateTemplate: (id: number, data: any) =>
    request<any>(`/creation/prompts/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteTemplate: (id: number) =>
    request<any>(`/creation/prompts/${id}`, { method: "DELETE" }),
  cloneTemplate: (id: number) =>
    request<any>(`/creation/prompts/${id}/clone`, { method: "POST" }),
  seedTemplates: () =>
    request<any>("/creation/prompts/seed", { method: "POST" }),
  getTemplateModules: (templateId: number) =>
    request<any>(`/creation/prompts/${templateId}/modules`),
  createTemplateModule: (templateId: number, data: any) =>
    request<any>(`/creation/prompts/${templateId}/modules`, { method: "POST", body: JSON.stringify(data) }),
  updateTemplateModule: (templateId: number, moduleId: number, data: any) =>
    request<any>(`/creation/prompts/${templateId}/modules/${moduleId}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteTemplateModule: (templateId: number, moduleId: number) =>
    request<any>(`/creation/prompts/${templateId}/modules/${moduleId}`, { method: "DELETE" }),
  reorderTemplateModules: (templateId: number, ids: number[]) =>
    request<any>(`/creation/prompts/${templateId}/modules/reorder`, { method: "POST", body: JSON.stringify({ ids }) }),

  // ── Content Library ──
  listContentCategories: () => request<any>("/creation/content-categories"),
  createContentCategory: (data: { name: string; sort_order?: number }) =>
    request<any>("/creation/content-categories", { method: "POST", body: JSON.stringify(data) }),
  updateContentCategory: (id: number, data: { name?: string; sort_order?: number }) =>
    request<any>(`/creation/content-categories/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteContentCategory: (id: number) =>
    request<any>(`/creation/content-categories/${id}`, { method: "DELETE" }),

  listContents: (params?: { category_id?: number; search?: string }) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([_, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/creation/contents${qs}`)
  },
  createContent: (data: { title?: string; content: string; category_id: number; tags?: string[] }) =>
    request<any>("/creation/contents", { method: "POST", body: JSON.stringify(data) }),
  batchCreateContents: (data: { texts: string[]; category_id: number }) =>
    request<any>("/creation/contents/batch", { method: "POST", body: JSON.stringify(data) }),
  updateContent: (id: number, data: { title?: string; content?: string; category_id?: number; tags?: string[]; is_active?: boolean }) =>
    request<any>(`/creation/contents/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteContent: (id: number) =>
    request<any>(`/creation/contents/${id}`, { method: "DELETE" }),
  resolveContentRefs: (text: string) =>
    request<any>("/creation/resolve-refs", { method: "POST", body: JSON.stringify({ text }) }),

  // ── Company Profile Fields ──
  listProfileFields: () => request<any[]>("/creation/profile-fields"),
  createProfileField: (data: any) =>
    request<any>("/creation/profile-fields", { method: "POST", body: JSON.stringify(data) }),
  updateProfileField: (id: number, data: any) =>
    request<any>(`/creation/profile-fields/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteProfileField: (id: number) =>
    request<any>(`/creation/profile-fields/${id}`, { method: "DELETE" }),
  reorderProfileFields: (ids: number[]) =>
    request<any>("/creation/profile-fields/reorder", { method: "POST", body: JSON.stringify({ ids }) }),

  // ── Chat Sessions ──
  createChatSession: (data: any) =>
    request<any>("/creation/chat/sessions", { method: "POST", body: JSON.stringify(data) }),
  listChatSessions: () => request<any>("/creation/chat/sessions"),
  getChatSession: (id: number) => request<any>(`/creation/chat/sessions/${id}`),
  deleteChatSession: (id: number) =>
    request<any>(`/creation/chat/sessions/${id}`, { method: "DELETE" }),
  updateChatSession: (id: number, data: { model_slot?: string; title?: string; context_turns?: number }) =>
    request<any>(`/creation/chat/sessions/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  getMessage: (sessionId: number, messageId: number) =>
    request<any>(`/creation/chat/sessions/${sessionId}/messages/${messageId}`),
  deleteMessage: (sessionId: number, messageId: number) =>
    request<any>(`/creation/chat/sessions/${sessionId}/messages/${messageId}`, { method: "DELETE" }),
  messageToLibrary: (sessionId: number, messageId: number, data: { category_id: number; title?: string }) =>
    request<any>(`/creation/chat/sessions/${sessionId}/messages/${messageId}/to-library`, { method: "POST", body: JSON.stringify(data) }),
}

// ── Media Production API (Phase 3) ──
export const mediaApi = {
  // TTS
  generateTTS: (data: { text: string; voice?: string; engine?: string; speed?: number; emotion?: string; emotion_alpha?: number; emotion_vector?: number[]; creation_record_id?: number }) =>
    request<any>("/media/tts", { method: "POST", body: JSON.stringify(data), timeout: 30_000, retries: 0 }),
  generateTTSCompare: (data: { text: string; engines: string[]; voice?: string; speed?: number }) =>
    request<any>("/media/tts-compare", { method: "POST", body: JSON.stringify(data), timeout: 30_000, retries: 0 }),
  listVoices: (engine?: string) =>
    request<any>(`/media/voices${engine ? `?engine=${engine}` : ""}`),
  listTtsEngines: () => request<{ items: Array<{ value: string; label: string; desc: string; recommended?: boolean }> }>("/media/tts-engines"),

  // Subtitle
  generateSubtitle: (data: { word_timestamps: any[]; style?: string; creation_record_id?: number }) =>
    request<any>("/media/subtitle", { method: "POST", body: JSON.stringify(data) }),
  listSubtitleStyles: () => request<any>("/media/subtitle-styles"),

  // Compose
  composeVideo: (data: any) =>
    request<any>("/media/compose", { method: "POST", body: JSON.stringify(data) }),

  // Full Pipeline
  runPipeline: (data: {
    text: string; voice?: string; tts_engine?: string; speed?: number;
    emotion?: string; emotion_alpha?: number; emotion_vector?: number[];
    subtitle_style?: string; background_path?: string;
    avatar_id?: string; avatar_engine?: string;
    pip_position?: string; pip_scale?: number;
    bgm_path?: string; bgm_volume?: number;
    output_resolution?: string; creation_record_id?: number;
  }) =>
    request<any>("/media/pipeline", { method: "POST", body: JSON.stringify(data), timeout: 30_000, retries: 0 }),

  // Tasks
  listTasks: (params?: Record<string, string | number>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([_, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/media/tasks${qs}`)
  },
  getTask: (id: number) => request<any>(`/media/tasks/${id}`),
  getOutputUrl: (taskId: number) => `/api/media/output/${taskId}`,

  // Motion styles
  listMotionStyles: () => request<any>("/media/motion-styles"),
  generateAvatarVideo: (data: {
    audio_path?: string; tts_task_id?: number;
    avatar_id?: string; engine?: string; motion_style?: string;
  }) =>
    request<any>("/media/generate-avatar-video", { method: "POST", body: JSON.stringify(data), timeout: 30_000 }),

  // Silicon (硅基智能) Avatar Management
  listSiliconAvatars: () => request<any>("/media/silicon-avatars"),
  createSiliconAvatar: (data: { name: string; video_url: string }) =>
    request<any>("/media/silicon-avatars/create", { method: "POST", body: JSON.stringify(data), timeout: 60_000 }),

  // Shanjian (闪剪AI) Avatar Management
  listShanjianAvatars: () => request<any>("/media/shanjian-avatars"),
  createShanjianAvatar: (data: { name: string; video_url: string }) =>
    request<any>("/media/shanjian-avatars/create", { method: "POST", body: JSON.stringify(data), timeout: 60_000 }),

  // Voice Profiles (custom broadcaster voices)
  listVoiceProfiles: () => request<any>("/media/voice-profiles"),
  getVoiceProfile: (id: number) => request<any>(`/media/voice-profiles/${id}`),
  uploadVoiceProfile: (formData: FormData) =>
    fetch("/api/media/voice-profiles", { method: "POST", body: formData }).then(r => r.json()),
  updateVoiceProfile: (id: number, formData: FormData) =>
    fetch(`/api/media/voice-profiles/${id}`, { method: "PUT", body: formData }).then(r => r.json()),
  deleteVoiceProfile: (id: number) =>
    request<any>(`/media/voice-profiles/${id}`, { method: "DELETE" }),
  voiceSampleUrl: (id: number) => `/api/media/voice-profiles/${id}/play`,
  retranscribeVoiceProfile: (id: number) =>
    request<any>(`/media/voice-profiles/${id}/retranscribe`, { method: "POST" }),

  // Avatar Profiles (custom broadcaster images/videos)
  listAvatarProfiles: () => request<any>("/media/avatar-profiles"),
  getAvatarProfile: (id: number) => request<any>(`/media/avatar-profiles/${id}`),
  uploadAvatarProfile: (formData: FormData) =>
    fetch("/api/media/avatar-profiles", { method: "POST", body: formData }).then(r => r.json()),
  updateAvatarProfile: (id: number, formData: FormData) =>
    fetch(`/api/media/avatar-profiles/${id}`, { method: "PUT", body: formData }).then(r => r.json()),
  deleteAvatarProfile: (id: number) =>
    request<any>(`/media/avatar-profiles/${id}`, { method: "DELETE" }),
  avatarThumbnailUrl: (id: number) => `/api/media/avatar-profiles/${id}/thumbnail`,

  // Library (成品库)
  listLibrary: (params?: Record<string, string | number | boolean>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([_, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/media/library${qs}`)
  },
  updateLibraryAsset: (id: number, data: any) =>
    request<any>(`/media/library/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  batchLibraryAction: (data: { ids: number[]; action: string; tags?: string[] }) =>
    request<any>("/media/library/batch", { method: "POST", body: JSON.stringify(data) }),
  libraryPlayUrl: (id: number) => `/api/media/library/${id}/play`,
  clearAllVoiceProfiles: () => request<any>("/media/voice-profiles/clear-all", { method: "DELETE" }),
  clearAllAvatarProfiles: () => request<any>("/media/avatar-profiles/clear-all", { method: "DELETE" }),
  clearAllLibrary: (taskType?: string) => {
    const qs = taskType ? `?task_type=${taskType}` : ""
    return request<any>(`/media/library/clear-all${qs}`, { method: "DELETE" })
  },
}

// ── Publishing API (Phase 4) ──
export const publishApi = {
  // Accounts
  listAccounts: () => request<any>("/publish/accounts"),
  getAccount: (id: number) => request<any>(`/publish/accounts/${id}`),
  createAccount: (data: any) =>
    request<any>("/publish/accounts", { method: "POST", body: JSON.stringify(data) }),
  updateAccount: (id: number, data: any) =>
    request<any>(`/publish/accounts/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteAccount: (id: number) =>
    request<any>(`/publish/accounts/${id}`, { method: "DELETE" }),
  verifyAccount: (id: number) =>
    request<any>(`/publish/accounts/${id}/verify`, { method: "POST" }),

  // Tasks
  listTasks: (params?: Record<string, string | number>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([_, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/publish/tasks${qs}`)
  },
  getTask: (id: number) => request<any>(`/publish/tasks/${id}`),
  createTask: (data: any) =>
    request<any>("/publish/tasks", { method: "POST", body: JSON.stringify(data) }),
  distribute: (data: any) =>
    request<any>("/publish/distribute", { method: "POST", body: JSON.stringify(data) }),
  retryTask: (id: number) =>
    request<any>(`/publish/tasks/${id}/retry`, { method: "POST" }),
  cancelTask: (id: number) =>
    request<any>(`/publish/tasks/${id}/cancel`, { method: "POST" }),

  // Platform info
  listPlatforms: () => request<any>("/publish/platforms"),
}

// ── Pipeline API (Phase 5) ──
export const pipelineApi = {
  // Configs
  listConfigs: () => request<any>("/pipeline/configs"),
  getConfig: (id: number) => request<any>(`/pipeline/configs/${id}`),
  createConfig: (data: any) =>
    request<any>("/pipeline/configs", { method: "POST", body: JSON.stringify(data) }),
  updateConfig: (id: number, data: any) =>
    request<any>(`/pipeline/configs/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteConfig: (id: number) =>
    request<any>(`/pipeline/configs/${id}`, { method: "DELETE" }),

  // Runs
  startRun: (configId: number) =>
    request<any>(`/pipeline/configs/${configId}/run`, { method: "POST" }),
  listRuns: (params?: Record<string, string | number>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([_, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/pipeline/runs${qs}`)
  },
  getRun: (id: number) => request<any>(`/pipeline/runs/${id}`),
  approveRun: (id: number) =>
    request<any>(`/pipeline/runs/${id}/approve`, { method: "POST" }),
  getAbAnalysis: (runId: number) =>
    request<any>(`/pipeline/runs/${runId}/ab-analysis`),

  // Analytics
  recordPerformance: (data: any) =>
    request<any>("/pipeline/performance", { method: "POST", body: JSON.stringify(data) }),
  getStrategy: () => request<any>("/pipeline/strategy"),
}

// ── Demand Profiles ─────────────────────────────────────────────────────

export const demandProfileApi = {
  list: () => request<any[]>("/demand-profiles/"),
  getActive: () => request<any>("/demand-profiles/active"),
  get: (id: number) => request<any>(`/demand-profiles/${id}`),
  create: (data: any) =>
    request<any>("/demand-profiles/", { method: "POST", body: JSON.stringify(data) }),
  update: (id: number, data: any) =>
    request<any>(`/demand-profiles/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  delete: (id: number) =>
    request<any>(`/demand-profiles/${id}`, { method: "DELETE" }),
  activate: (id: number) =>
    request<any>(`/demand-profiles/${id}/activate`, { method: "POST" }),

  // Template marketplace
  listTemplates: () => request<any[]>("/demand-profiles/templates/marketplace"),
  importTemplate: (templateId: string, activate: boolean = false, contentFocus?: string) =>
    request<any>("/demand-profiles/templates/import", {
      method: "POST",
      body: JSON.stringify({
        template_id: templateId,
        activate,
        ...(contentFocus != null && contentFocus !== "" ? { content_focus: contentFocus } : {}),
      }),
    }),

  // Scoring
  scoreSingle: (videoId: number) =>
    request<any>(`/demand-profiles/score/single/${videoId}`, { method: "POST" }),
  backfillScores: (videoIds?: number[], limit: number = 200) =>
    request<any>("/demand-profiles/score/backfill", {
      method: "POST",
      body: JSON.stringify({ video_ids: videoIds, limit }),
    }),
  abCompare: (videoIds: number[]) =>
    request<any>("/demand-profiles/score/ab-compare", {
      method: "POST",
      body: JSON.stringify({ video_ids: videoIds }),
    }),
}

// ── Recommendations ─────────────────────────────────────────────────────

export const recommendationApi = {
  listPending: (params?: Record<string, string | number>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([_, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/demand-profiles/recommendations/pending${qs}`)
  },
  listQualityCopy: (params?: { limit?: number; offset?: number; keyword?: string }) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([_, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<{ items: any[]; total: number }>(`/demand-profiles/quality-copy${qs}`)
  },
  updateStatus: (id: number, status: string) =>
    request<any>(`/demand-profiles/recommendations/${id}/status`, {
      method: "PUT",
      body: JSON.stringify({ status }),
    }),
  stats: () => request<any>("/demand-profiles/recommendations/stats"),
}

// ── Learning ────────────────────────────────────────────────────────────

export const learningApi = {
  dashboard: () => request<any>("/demand-profiles/learning/dashboard"),
  applyLearning: () => request<any>("/demand-profiles/learning/apply", { method: "POST" }),
  resetLearning: (profileId?: number) =>
    request<any>(`/demand-profiles/learning/reset${profileId ? `?profile_id=${profileId}` : ""}`, {
      method: "POST",
    }),
  circuitBreakers: () => request<any[]>("/demand-profiles/system/circuit-breakers"),
}

// ── Script Template Library (话术库) ──────────────────────────────────

export const scriptTemplateApi = {
  list: (params?: { category?: string; search?: string; page?: number; page_size?: number }) => {
    const qs = new URLSearchParams()
    if (params?.category) qs.set("category", params.category)
    if (params?.search) qs.set("search", params.search)
    if (params?.page) qs.set("page", String(params.page))
    if (params?.page_size) qs.set("page_size", String(params.page_size))
    return request<any>(`/script-templates?${qs.toString()}`)
  },
  create: (data: { category: string; title?: string; content: string; tags?: string[]; notes?: string }) =>
    request<any>("/script-templates", { method: "POST", body: JSON.stringify(data) }),
  update: (id: number, data: { category?: string; title?: string; content?: string; tags?: string[]; notes?: string }) =>
    request<any>(`/script-templates/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  delete: (id: number) =>
    request<any>(`/script-templates/${id}`, { method: "DELETE" }),
  extract: (videoId: number) =>
    request<any>(`/script-templates/extract/${videoId}`, { method: "POST" }),
  stats: () => request<any>("/script-templates/stats"),
  clearAll: (category?: string) =>
    request<any>(`/script-templates/clear-all/${category || "all"}`, { method: "DELETE" }),
}

// ── BGM Library ─────────────────────────────────────────────────────────

export const bgmApi = {
  list: (params?: { genre?: string; mood?: string; search?: string; page?: number; page_size?: number }) => {
    const qs = new URLSearchParams()
    if (params?.genre) qs.set("genre", params.genre)
    if (params?.mood) qs.set("mood", params.mood)
    if (params?.search) qs.set("search", params.search)
    if (params?.page) qs.set("page", String(params.page))
    if (params?.page_size) qs.set("page_size", String(params.page_size))
    return request<any>(`/bgm?${qs.toString()}`)
  },
  upload: (formData: FormData) =>
    fetch(`${BASE}/bgm/upload`, { method: "POST", body: formData }).then(r => {
      if (!r.ok) throw new Error("Upload failed")
      return r.json()
    }),
  update: (id: number, data: { name?: string; description?: string; genre?: string; mood?: string; tags?: string[] }) =>
    request<any>(`/bgm/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  delete: (id: number) =>
    request<any>(`/bgm/${id}`, { method: "DELETE" }),
  playUrl: (id: number) => `${BASE}/bgm/${id}/play`,
  clearAll: () => request<any>("/bgm/clear-all", { method: "DELETE" }),
}

// ── SEO Keyword Library ─────────────────────────────────────────────────

export const seoLibraryApi = {
  list: (params?: { category?: string; search?: string; sort_by?: string; page?: number; page_size?: number }) => {
    const qs = new URLSearchParams()
    if (params?.category) qs.set("category", params.category)
    if (params?.search) qs.set("search", params.search)
    if (params?.sort_by) qs.set("sort_by", params.sort_by)
    if (params?.page) qs.set("page", String(params.page))
    if (params?.page_size) qs.set("page_size", String(params.page_size))
    return request<any>(`/seo-library?${qs.toString()}`)
  },
  create: (data: { keyword: string; category?: string; source_search_keyword?: string }) =>
    request<any>("/seo-library", { method: "POST", body: JSON.stringify(data) }),
  delete: (id: number) =>
    request<any>(`/seo-library/${id}`, { method: "DELETE" }),
  autoCollect: () =>
    request<any>("/seo-library/auto-collect", { method: "POST" }),
  stats: () => request<any>("/seo-library/stats"),
  clearAll: (category?: string) => {
    const qs = category ? `?category=${category}` : ""
    return request<any>(`/seo-library/clear-all${qs}`, { method: "DELETE" })
  },
}

// ── Unified Asset Center ───────────────────────────────────────────────

export const assetsApi = {
  list: (params?: { type?: string; keyword?: string; sort?: string; order?: string; limit?: number; offset?: number }) => {
    const qs = new URLSearchParams()
    if (params?.type) qs.set("type", params.type)
    if (params?.keyword) qs.set("keyword", params.keyword)
    if (params?.sort) qs.set("sort", params.sort)
    if (params?.order) qs.set("order", params.order)
    if (params?.limit) qs.set("limit", String(params.limit))
    if (params?.offset) qs.set("offset", String(params.offset))
    return request<any>(`/assets?${qs.toString()}`)
  },
  counts: () => request<any>("/assets/counts"),
}

// ── Creation Pipeline ──────────────────────────────────────────────────

export const creationPipelineApi = {
  create: (data: { video_id?: number; recommendation_id?: number; source_text?: string; target_depth?: string; creation_mode?: string; preset_id?: number }) =>
    request<any>("/creation-pipeline/", { method: "POST", body: JSON.stringify(data) }),
  list: (params?: Record<string, string | number>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([_, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any[]>(`/creation-pipeline/${qs}`)
  },
  get: (id: number) => request<any>(`/creation-pipeline/${id}`),
  start: (id: number) => request<any>(`/creation-pipeline/${id}/start`, { method: "POST" }),
  pause: (id: number) => request<any>(`/creation-pipeline/${id}/pause`, { method: "POST" }),
  cancel: (id: number) => request<any>(`/creation-pipeline/${id}/cancel`, { method: "POST" }),
  retry: (id: number) => request<any>(`/creation-pipeline/${id}/retry`, { method: "POST" }),
  editStep: (id: number, stepName: string, content: string) =>
    request<any>(`/creation-pipeline/${id}/edit`, {
      method: "PUT",
      body: JSON.stringify({ step_name: stepName, content }),
    }),
  streamUrl: (id: number) => `${BASE}/creation-pipeline/${id}/stream`,

  // Presets
  listPresets: () => request<any[]>("/creation-pipeline/presets/list"),
  createPreset: (data: any) => request<any>("/creation-pipeline/presets/", { method: "POST", body: JSON.stringify(data) }),
  updatePreset: (id: number, data: any) => request<any>(`/creation-pipeline/presets/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deletePreset: (id: number) => request<any>(`/creation-pipeline/presets/${id}`, { method: "DELETE" }),

  // AI Chat
  chatUrl: () => `${BASE}/creation-pipeline/chat`,
}

// ── Author Discovery Config ──────────────────────────────────────────

export const authorDiscoveryConfigApi = {
  get: () => request<any>("/author-discovery-config"),
  update: (data: {
    w_content_alignment: number
    w_conversion_power: number
    w_viral_reproduction: number
    w_low_fan_viral: number
    w_engagement_quality: number
    w_update_activity: number
    w_negative_filter: number
    low_fan_ceiling?: number
    low_fan_ultra_low?: number
    low_fan_low?: number
    low_fan_small?: number
    threshold_strong_match?: number
    threshold_potential?: number
    threshold_normal?: number
    auto_deep_analysis?: boolean
    auto_deep_threshold?: number
    max_deep_per_cycle?: number
  }) => request<any>("/author-discovery-config", { method: "PUT", body: JSON.stringify(data) }),
  loadPreset: (presetName: string) =>
    request<any>(`/author-discovery-config/presets/${presetName}`, { method: "POST" }),
  deepAnalyze: (secUid: string) =>
    request<any>(`/author-discovery-config/deep-analyze/${secUid}`, { method: "POST" }),
  batchScore: () =>
    request<any>("/author-discovery-config/batch-score", { method: "POST" }),
  stats: () => request<any>("/author-discovery-config/stats"),

  // Author Recommendations (review queue)
  listPendingAuthors: (params?: Record<string, string | number>) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([_, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)])
    ).toString() : ""
    return request<any>(`/author-discovery-config/recommendations/pending${qs}`)
  },
  updateAuthorRecStatus: (id: number, status: string) =>
    request<any>(`/author-discovery-config/recommendations/${id}/status`, {
      method: "PUT",
      body: JSON.stringify({ status }),
    }),
  authorRecStats: () => request<any>("/author-discovery-config/recommendations/stats"),
}

export const systemApi = {
  status: () => request<{
    tasks: Array<{ type: string; detail: string; elapsed_seconds: number }>
    throttle: { remaining: number; cooldown: number; is_busy: boolean; current_keyword: string; consecutive_ok: number }
    database: { status: string; message: string }
    queue: { status: string; pending: number; running: number }
    backfill: { running: boolean; done: number; total: number; current: string }
    auto_pipeline: { enabled: boolean; interval_minutes: number; active_pipeline: any }
  }>("/system/status", { timeout: 5000, retries: 0 }),
}
