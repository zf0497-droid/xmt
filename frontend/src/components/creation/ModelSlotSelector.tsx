import { useQuery } from "@tanstack/react-query"
import { creationApi } from "@/lib/api"
import { Cpu } from "lucide-react"

interface ModelSlotSelectorProps {
  value: string
  onChange: (value: string) => void
  className?: string
}

export function ModelSlotSelector({ value, onChange, className = "" }: ModelSlotSelectorProps) {
  const { data: models } = useQuery({
    queryKey: ["creation-models"],
    queryFn: creationApi.getModels,
  })

  // 后端返回 {slot, label, model}[]，fallback 到默认列表
  const slots: { slot: string; label: string }[] = Array.isArray(models) && models.length > 0
    ? models
    : [
      { slot: "default", label: "默认模型" },
      { slot: "fast", label: "快速模型" },
      { slot: "standard", label: "标准模型" },
      { slot: "advanced", label: "高级模型" },
    ]

  return (
    <div className={`flex items-center gap-2 ${className}`}>
      <Cpu className="h-4 w-4 text-muted-foreground shrink-0" />
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-8 px-2 rounded-md border bg-card text-sm text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
      >
        {slots.map((s) => (
          <option key={s.slot} value={s.slot}>
            {s.label}
          </option>
        ))}
      </select>
    </div>
  )
}
