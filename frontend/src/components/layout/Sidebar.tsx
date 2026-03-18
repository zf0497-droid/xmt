import { NavLink, useLocation } from "react-router-dom"
import {
  Gauge,
  Database,
  Settings,
  Flame,
  Activity,
  Sparkles,
} from "lucide-react"
import { cn } from "@/lib/utils"

// Simplified navigation structure
const mainNavItems = [
  {
    to: "/",
    icon: Gauge,
    label: "洞察",
    description: "搜索发现",
  },
  {
    to: "/resources",
    icon: Database,
    label: "资源",
    description: "博主 · 音频 · 视频",
  },
  {
    to: "/creation",
    icon: Sparkles,
    label: "创作",
    description: "文案 · 原创 · 二创",
  },
  {
    to: "/monitor",
    icon: Activity,
    label: "监控",
    description: "实时状态",
  },
]


export function Sidebar() {
  const location = useLocation()

  // Check if a path is active (handles sub-routes)
  const isPathActive = (path: string) => {
    if (path === "/") return location.pathname === "/"
    return location.pathname.startsWith(path)
  }

  return (
    <aside className="fixed left-0 top-0 z-40 h-screen w-52 border-r bg-card flex flex-col">
      {/* Logo */}
      <div className="flex items-center gap-2.5 px-5 h-14 border-b">
        <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-primary/10">
          <Flame className="h-5 w-5 text-primary" />
        </div>
        <div>
          <span className="font-bold text-sm tracking-tight">新媒体智能运营系统</span>
        </div>
      </div>

      {/* Main Navigation */}
      <nav className="flex-1 py-4 px-3">
        <div className="space-y-1">
          {mainNavItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              className={() =>
                cn(
                  "flex items-center gap-3 px-3 py-3 rounded-lg text-sm font-medium transition-all",
                  isPathActive(item.to)
                    ? "bg-primary/10 text-primary shadow-sm"
                    : "text-muted-foreground hover:text-foreground hover:bg-accent"
                )
              }
            >
              <item.icon className="h-5 w-5 shrink-0" />
              <div className="flex-1 min-w-0">
                <div className="truncate">{item.label}</div>
                <div className="text-[10px] text-muted-foreground/70 truncate mt-0.5">
                  {item.description}
                </div>
              </div>
            </NavLink>
          ))}
        </div>

        {/* Separator */}
        <div className="my-4 border-t" />

        {/* Settings */}
        <NavLink
          to="/settings"
          className={() =>
            cn(
              "flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all",
              isPathActive("/settings")
                ? "bg-primary/10 text-primary shadow-sm"
                : "text-muted-foreground hover:text-foreground hover:bg-accent"
            )
          }
        >
          <Settings className="h-4.5 w-4.5 shrink-0" />
          <span>设置</span>
        </NavLink>
      </nav>
    </aside>
  )
}
