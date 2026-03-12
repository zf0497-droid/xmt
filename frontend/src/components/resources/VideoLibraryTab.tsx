import { lazy, Suspense } from "react"

const Videos = lazy(() => import("@/pages/Videos"))

function Loading() {
  return <div className="flex items-center justify-center h-40 text-sm text-muted-foreground">加载中...</div>
}

export default function VideoLibraryTab() {
  return (
    <Suspense fallback={<Loading />}>
      <Videos />
    </Suspense>
  )
}
