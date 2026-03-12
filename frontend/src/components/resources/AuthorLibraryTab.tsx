import { lazy, Suspense } from "react"

const Authors = lazy(() => import("@/pages/Authors"))

function Loading() {
  return <div className="flex items-center justify-center h-40 text-sm text-muted-foreground">加载中...</div>
}

export default function AuthorLibraryTab() {
  return (
    <Suspense fallback={<Loading />}>
      <Authors />
    </Suspense>
  )
}
