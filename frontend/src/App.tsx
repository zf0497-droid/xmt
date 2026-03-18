import { useState } from "react"
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom"
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query"
import { Toaster } from "sonner"
import { Layout } from "@/components/layout/Layout"

// Primary pages (simplified structure)
import Dashboard from "@/pages/Dashboard"
import ResourceHub from "@/pages/ResourceHub"
import Settings from "@/pages/Settings"
import IntentionConfig from "@/pages/IntentionConfig"
import MonitorDashboard from "@/pages/MonitorDashboard"
import ContentCreation from "@/pages/ContentCreation"

// Detail sub-pages (still need direct routes)
import AuthorDetail from "@/pages/AuthorDetail"
import AuthorCompare from "@/pages/AuthorCompare"
import VideoDetail from "@/pages/VideoDetail"

// Onboarding
import OnboardingWizard from "@/components/onboarding/OnboardingWizard"
import { demandProfileApi } from "@/lib/api"

// Legacy pages kept for direct access and workbench embedding
// (loaded lazily via workbench/operations tabs)

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 10000,
      refetchOnWindowFocus: false,
    },
    mutations: {
      retry: 2,
      retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 5000),
    },
  },
})

function OnboardingGate({ children }: { children: React.ReactNode }) {
  const [dismissed, setDismissed] = useState(() => localStorage.getItem("onboarding_done") === "1")

  const { data: profiles, isLoading } = useQuery({
    queryKey: ["demand-profiles"],
    queryFn: demandProfileApi.list,
    enabled: !dismissed,
  })

  // Show wizard if no profiles exist and user hasn't dismissed
  const showWizard = !dismissed && !isLoading && (!profiles || profiles.length === 0)

  if (showWizard) {
    return (
      <OnboardingWizard
        onComplete={() => {
          localStorage.setItem("onboarding_done", "1")
          setDismissed(true)
        }}
        onSkip={() => {
          localStorage.setItem("onboarding_done", "1")
          setDismissed(true)
        }}
      />
    )
  }

  return <>{children}</>
}

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <OnboardingGate>
        <Routes>
          <Route element={<Layout />}>
            {/* ── Primary routes ── */}
            <Route path="/" element={<Dashboard />} />
            <Route path="/resources" element={<ResourceHub />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/intention-config" element={<IntentionConfig />} />
            <Route path="/monitor" element={<MonitorDashboard />} />

            {/* ── Detail sub-pages ── */}
            <Route path="/authors/:id" element={<AuthorDetail />} />
            <Route path="/authors/compare" element={<AuthorCompare />} />
            <Route path="/videos/:id" element={<VideoDetail />} />

            {/* ── Legacy route redirects ── */}
            <Route path="/workbench" element={<Navigate to="/" replace />} />
            <Route path="/operations" element={<Navigate to="/" replace />} />
            <Route path="/discover" element={<Navigate to="/" replace />} />
            <Route path="/benchmark" element={<Navigate to="/resources" replace />} />
            <Route path="/authors" element={<Navigate to="/resources" replace />} />
            <Route path="/videos" element={<Navigate to="/resources" replace />} />
            <Route path="/library" element={<Navigate to="/resources" replace />} />
            <Route path="/creation" element={<ContentCreation />} />
            <Route path="/media-assets" element={<Navigate to="/resources" replace />} />
            <Route path="/media-library" element={<Navigate to="/resources" replace />} />
            <Route path="/topics" element={<Navigate to="/" replace />} />
            <Route path="/publish" element={<Navigate to="/" replace />} />
            <Route path="/pipeline" element={<Navigate to="/" replace />} />
            <Route path="/analytics" element={<Navigate to="/" replace />} />

            {/* Catch-all → dashboard */}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
        </OnboardingGate>
      </BrowserRouter>
      <Toaster
        position="top-right"
        richColors
        theme="dark"
        toastOptions={{
          style: {
            background: "#131320",
            border: "1px solid #27273a",
          },
        }}
      />
    </QueryClientProvider>
  )
}

export default App
