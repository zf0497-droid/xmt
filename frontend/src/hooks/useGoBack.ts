import { useCallback } from "react"
import { useNavigate } from "react-router-dom"

/**
 * Smart "go back" hook that checks whether browser history has a previous
 * SPA entry.  When the page was opened directly (e.g. bookmark, manual URL,
 * or after a full-page reload) the history stack is empty, so a plain
 * `navigate(-1)` would leave the SPA entirely.  This hook falls back to a
 * configurable default route instead.
 *
 * It works by recording a sentinel in `sessionStorage` on first render.
 * If the sentinel doesn't exist yet, we know this is the first page in the
 * current tab session, so `history.back()` would exit.
 */

const SPA_KEY = "__spa_nav"

export function useGoBack(fallback = "/") {
  const navigate = useNavigate()

  return useCallback(() => {
    if (window.history.length > 1 && sessionStorage.getItem(SPA_KEY)) {
      navigate(-1)
    } else {
      navigate(fallback, { replace: true })
    }
  }, [navigate, fallback])
}

// Mark every SPA navigation so we know history.back() is safe.
// This is called once in Layout on mount.
export function markSpaNavigation() {
  sessionStorage.setItem(SPA_KEY, "1")
}
