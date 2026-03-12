/**
 * Module-level search state manager.
 * Owns the SSE stream lifecycle so that page navigation never interrupts a running search.
 * React components consume state via useSyncExternalStore(subscribe, getSnapshot).
 */

import { discoveryApi } from "@/lib/api"

// ── Types ──────────────────────────────────────────────────────────────

export interface PostProgress {
  step: number
  total_steps: number
  label: string
  status: string
  current?: number
  total?: number
}

export interface SearchState {
  keyword: string
  searchType: string
  isStreaming: boolean
  items: any[]
  page: number
  total: number
  done: boolean
  error: string | null
  searchTriggered: boolean
  localMonitored: Set<string>
  relatedKeywords: string[]
  cooldownRemaining: number
  sortBy: string
  timeFilter: string
  startedAt: number
  postProgress: PostProgress | null
}

// ── Module-level mutable state ─────────────────────────────────────────

const _state: SearchState = {
  keyword: "",
  searchType: "video",
  isStreaming: false,
  items: [],
  page: 0,
  total: 0,
  done: false,
  error: null,
  searchTriggered: false,
  localMonitored: new Set(),
  relatedKeywords: [],
  cooldownRemaining: 0,
  sortBy: "default",
  timeFilter: "",
  startedAt: 0,
  postProgress: null,
}

let _controller: AbortController | null = null
let _cooldownTimer: ReturnType<typeof setInterval> | null = null
let _cooldownAutoRetried = false
let _lastSearchTime = 0
let _hooksTaskId: string | null = null
let _hooksPollTimer: ReturnType<typeof setInterval> | null = null

// ── Snapshot (immutable reference for React) ───────────────────────────

let _snapshot: SearchState = { ..._state, localMonitored: new Set(_state.localMonitored) }

const _listeners = new Set<() => void>()

function _notify() {
  _snapshot = {
    ..._state,
    localMonitored: new Set(_state.localMonitored),
    items: _state.items,
    relatedKeywords: [..._state.relatedKeywords],
    postProgress: _state.postProgress ? { ..._state.postProgress } : null,
  }
  _listeners.forEach((fn) => fn())
}

// ── React 18 external store interface ──────────────────────────────────

export function subscribe(listener: () => void): () => void {
  _listeners.add(listener)
  return () => { _listeners.delete(listener) }
}

export function getSnapshot(): SearchState {
  return _snapshot
}

// ── Actions ────────────────────────────────────────────────────────────

export function setKeyword(kw: string) {
  _state.keyword = kw
  _cooldownAutoRetried = false
  _notify()
}

export function setSearchType(st: string) {
  _state.searchType = st
  _notify()
}

export function setSortBy(v: string) {
  _state.sortBy = v
  _notify()
}

export function setTimeFilter(v: string) {
  _state.timeFilter = v
  _notify()
}

export function updateLocalMonitored(secUid: string, add: boolean) {
  if (add) {
    _state.localMonitored.add(secUid)
  } else {
    _state.localMonitored.delete(secUid)
  }
  _notify()
}

export function updateItemMonitorState(secUid: string, monitored: boolean) {
  _state.items = _state.items.map((item) => {
    if (item._result_type === "video" && item.author?.sec_uid === secUid) {
      return { ...item, author: { ...item.author, is_monitored: monitored } }
    }
    if (item._result_type === "user" && item.sec_uid === secUid) {
      return { ...item, is_monitored: monitored }
    }
    return item
  })
  _notify()
}

export function clearError() {
  _state.error = null
  _notify()
}

export function clearFilters() {
  _state.sortBy = "default"
  _state.timeFilter = ""
  _notify()
}

function _startCooldown(secs: number) {
  _state.cooldownRemaining = secs
  if (_cooldownTimer) clearInterval(_cooldownTimer)
  _cooldownTimer = setInterval(() => {
    _state.cooldownRemaining--
    if (_state.cooldownRemaining <= 0) {
      if (_cooldownTimer) clearInterval(_cooldownTimer)
      _cooldownTimer = null
      if (!_cooldownAutoRetried) {
        _cooldownAutoRetried = true
        _state.error = null
        _state.cooldownRemaining = 0
        _notify()
        setTimeout(() => startSearch(), 500)
        return
      } else {
        _state.cooldownRemaining = 0
        _state.error = "搜索通道繁忙，请稍后点击重新搜索"
      }
    }
    _notify()
  }, 1000)
  _notify()
}

export function startSearch(overrides?: { keyword?: string; search_type?: string }) {
  const kw = (overrides?.keyword ?? _state.keyword).trim()
  if (!kw) return

  if (_controller) {
    _controller.abort()
    _controller = null
  }

  _state.keyword = kw
  _state.items = []
  _state.page = 0
  _state.total = 0
  _state.done = false
  _state.error = null
  _state.isStreaming = true
  _state.searchTriggered = true
  _state.localMonitored = new Set()
  _state.relatedKeywords = []
  _state.sortBy = "default"
  _state.timeFilter = ""
  _state.startedAt = Date.now()
  _state.postProgress = null
  _lastSearchTime = Date.now()

  const st = overrides?.search_type ?? _state.searchType

  _notify()

  const controller = discoveryApi.searchStream(
    { keyword: kw, search_type: st },
    {
      onPage: (data: any) => {
        _state.items = [..._state.items, ...data.items]
        _state.page = data.page
        _state.total = data.total_so_far
        if (data.page === 1 && data.related_keywords?.length) {
          _state.relatedKeywords = data.related_keywords
        }
        for (const item of data.items) {
          const author = item.author || {}
          if (author.is_monitored && author.sec_uid) {
            _state.localMonitored.add(author.sec_uid)
          }
          if (item._result_type === "user" && item.is_monitored && item.sec_uid) {
            _state.localMonitored.add(item.sec_uid)
          }
        }
        _notify()
      },
      onDone: (data) => {
        _state.total = data.total
        _state.done = true
        _state.isStreaming = false
        _notify()
      },
      onError: (error) => {
        _state.error = error
        _state.isStreaming = false
        if (error.includes("冷却") || error.includes("429")) {
          const match = error.match(/(\d+)\s*秒/)
          const secs = match ? parseInt(match[1]) : 30
          _startCooldown(secs)
        }
        _notify()
      },
      onSorted: (data) => {
        if (data?.top) {
          _state.total = data.total ?? _state.total
        }
        _notify()
      },
      onProgress: (data) => {
        _state.postProgress = data
        _notify()
      },
      onHooksStarted: (data) => {
        _hooksTaskId = data.task_id
        _startHooksPolling(data.task_id)
      },
      onPostDone: () => {
        if (!_hooksTaskId) {
          _state.postProgress = null
          _notify()
        }
      },
      onCookieExpired: (data) => {
        _state.isStreaming = false
        _state.done = true
        _state.error = null
        _notify()
        _cookieExpiredCallback?.(data)
      },
      onCaptchaRequired: (data) => {
        _state.isStreaming = false
        _state.done = true
        _notify()
        _captchaCallback?.(data)
      },
    },
  )
  _controller = controller
}

function _startHooksPolling(taskId: string) {
  if (_hooksPollTimer) clearInterval(_hooksPollTimer)

  _state.postProgress = { step: 0, total_steps: 7, label: "后台处理中...", status: "running" }
  _notify()

  let _consecutive404 = 0

  _hooksPollTimer = setInterval(async () => {
    try {
      const p = await discoveryApi.getTaskProgress(taskId)
      if (!p) {
        _consecutive404++
        if (_consecutive404 >= 5) {
          if (_hooksPollTimer) clearInterval(_hooksPollTimer)
          _hooksPollTimer = null
          _hooksTaskId = null
          _state.postProgress = null
          _notify()
        }
        return
      }

      _consecutive404 = 0

      _state.postProgress = {
        step: p.done || 0,
        total_steps: p.total || 7,
        label: p.message || "处理中...",
        status: p.status || "running",
      }
      _notify()

      if (p.status === "completed" || p.status === "failed") {
        if (_hooksPollTimer) clearInterval(_hooksPollTimer)
        _hooksPollTimer = null
        _hooksTaskId = null
        setTimeout(() => {
          _state.postProgress = null
          _notify()
        }, 3000)
      }
    } catch {
      _consecutive404++
      if (_consecutive404 >= 5) {
        if (_hooksPollTimer) clearInterval(_hooksPollTimer)
        _hooksPollTimer = null
        _hooksTaskId = null
        _state.postProgress = null
        _notify()
      }
    }
  }, 2000)
}

export function cancelSearch() {
  if (_controller) {
    _controller.abort()
    _controller = null
  }
  // Don't clear hooks polling — background tasks should continue
  _state.isStreaming = false
  _state.done = true
  _notify()
}

export function retrySearch() {
  _cooldownAutoRetried = false
  const elapsed = Date.now() - _lastSearchTime
  if (elapsed < 5000) {
    return false
  }
  _state.error = null
  _notify()
  startSearch()
  return true
}

// ── Captcha / Cookie-expired bridge ────────────────────────────────────
// Discovery.tsx sets callbacks to handle captcha and cookie-expired events.

type CaptchaCallback = (data: any) => void
type CookieExpiredCallback = (data: { cookie_expired: boolean; message: string }) => void

let _captchaCallback: CaptchaCallback | null = null
let _cookieExpiredCallback: CookieExpiredCallback | null = null

export function setCaptchaCallback(cb: CaptchaCallback | null) {
  _captchaCallback = cb
}

export function setCookieExpiredCallback(cb: CookieExpiredCallback | null) {
  _cookieExpiredCallback = cb
}
