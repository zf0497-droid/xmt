import { lazy, Suspense } from "react"

const Discovery = lazy(() => import("@/pages/Discovery"))

export default function Dashboard() {
  return (
    <Suspense fallback={<div className="py-20 text-center text-sm text-muted-foreground">加载搜索模块...</div>}>
      <Discovery />
    </Suspense>
  )
}
