import { useEffect, useRef } from "react"
import { Outlet, useLocation, useNavigate } from "react-router-dom"
import { Sidebar } from "./Sidebar"
import { Header } from "./Header"
import { StatusBar } from "./StatusBar"
import { markSpaNavigation } from "@/hooks/useGoBack"

export function Layout() {
  const location = useLocation()
  const navigate = useNavigate()
  const historyDepth = useRef(0)

  // Track how deep into SPA navigation we are
  useEffect(() => {
    historyDepth.current += 1
    markSpaNavigation()
  }, [location.pathname])

  // On initial load: seed history so browser back gesture stays in SPA.
  // Push "/" underneath the current path so back goes to dashboard, not out of the app.
  useEffect(() => {
    if (location.pathname !== "/" && !sessionStorage.getItem("__spa_seeded")) {
      sessionStorage.setItem("__spa_seeded", "1")
      // Insert home as the "floor" entry
      window.history.replaceState({ spaFloor: true }, "", "/")
      window.history.pushState(null, "", location.pathname + location.search)
    } else {
      sessionStorage.setItem("__spa_seeded", "1")
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="min-h-screen flex flex-col">
      <Sidebar />
      <div className="ml-52 flex-1 flex flex-col">
        <Header />
        <main className="flex-1 p-6 pb-10">
          <Outlet />
        </main>
      </div>
      <StatusBar />
    </div>
  )
}
