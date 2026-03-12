import type { LucideIcon } from "lucide-react"
import { Card } from "@/components/ui/card"
import { cn } from "@/lib/utils"

interface StatsCardProps {
  title: string
  value: string | number
  icon: LucideIcon
  trend?: string
  className?: string
  iconColor?: string
}

export function StatsCard({ title, value, icon: Icon, trend, className, iconColor }: StatsCardProps) {
  return (
    <Card className={cn("p-5", className)}>
      <div className="flex items-start justify-between">
        <div className="space-y-2">
          <p className="text-sm text-muted-foreground">{title}</p>
          <p className="text-2xl font-bold tracking-tight">{value}</p>
          {trend && (
            <p className="text-xs text-muted-foreground">{trend}</p>
          )}
        </div>
        <div className={cn("p-2.5 rounded-lg bg-primary/10", iconColor)}>
          <Icon className="h-5 w-5 text-primary" />
        </div>
      </div>
    </Card>
  )
}
