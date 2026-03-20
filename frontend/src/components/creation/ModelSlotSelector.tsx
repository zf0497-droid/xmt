import { useQuery } from "@tanstack/react-query"
import { creationApi } from "@/lib/api"
import { Cpu } from "lucide-react"

interface ModelGroup {
  provider_id: string
  provider_name: string
  models: { slot: string; label: string; model: string; protocol: string }[]
}

interface ModelSlotSelectorProps {
  value: string
  onChange: (value: string) => void
  className?: string
}

export function ModelSlotSelector({ value, onChange, className = "" }: ModelSlotSelectorProps) {
  const { data: groups } = useQuery({
    queryKey: ["creation-models"],
    queryFn: creationApi.getModels,
  })

  const modelGroups: ModelGroup[] = Array.isArray(groups) && groups.length > 0 && groups[0]?.models
    ? groups
    : []

  const hasModels = modelGroups.some(g => g.models.length > 0)

  return (
    <div className={`flex items-center gap-2 ${className}`}>
      <Cpu className="h-4 w-4 text-muted-foreground shrink-0" />
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-8 px-2 rounded-md border bg-card text-sm text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
      >
        {hasModels ? (
          modelGroups.map((g) => (
            <optgroup key={g.provider_id} label={g.provider_name}>
              {g.models.map((m) => (
                <option key={m.slot} value={m.slot}>
                  {m.label}
                </option>
              ))}
            </optgroup>
          ))
        ) : (
          <option value="default">默认模型</option>
        )}
      </select>
    </div>
  )
}
