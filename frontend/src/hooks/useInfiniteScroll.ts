import { useCallback, useEffect, useRef } from "react"

/**
 * Robust infinite scroll hook using IntersectionObserver + callback ref.
 *
 * Uses a callback ref (not useRef) so the observer is set up/torn down
 * exactly when the sentinel DOM element mounts/unmounts. This handles
 * the common case where the sentinel doesn't exist on first render
 * (e.g. parent shows a loading spinner first).
 *
 * After each fetch completes (enabled flips true → false → true),
 * a manual visibility check fires to handle the "already intersecting"
 * edge case that IntersectionObserver won't re-fire for.
 */
export function useInfiniteScroll(
  onIntersect: () => void,
  enabled: boolean = true,
) {
  const callbackRef = useRef(onIntersect)
  const enabledRef = useRef(enabled)
  const observerRef = useRef<IntersectionObserver | null>(null)
  const elementRef = useRef<HTMLDivElement | null>(null)

  // Keep refs in sync every render
  callbackRef.current = onIntersect
  enabledRef.current = enabled

  // Callback ref: called by React when the DOM element mounts/unmounts
  const sentinelRef = useCallback((node: HTMLDivElement | null) => {
    // Tear down previous observer
    if (observerRef.current) {
      observerRef.current.disconnect()
      observerRef.current = null
    }

    elementRef.current = node
    if (!node) return

    // Create and attach observer
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting && enabledRef.current) {
          callbackRef.current()
        }
      },
      { rootMargin: "600px", threshold: 0 },
    )
    observer.observe(node)
    observerRef.current = observer
  }, [])

  // When enabled flips back to true (fetch finished), manually check
  // if sentinel is already visible and trigger if so.
  // IntersectionObserver won't re-fire for elements that were already
  // intersecting when the callback was last invoked.
  useEffect(() => {
    if (!enabled) return
    const el = elementRef.current
    if (!el) return

    const raf = requestAnimationFrame(() => {
      const rect = el.getBoundingClientRect()
      const vh = window.innerHeight || document.documentElement.clientHeight
      if (rect.top < vh + 600) {
        callbackRef.current()
      }
    })
    return () => cancelAnimationFrame(raf)
  }, [enabled])

  return sentinelRef
}
