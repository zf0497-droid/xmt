import { Building2, Pencil } from "lucide-react"

interface CompanyProfileBadgeProps {
  profile: any
  onEdit: () => void
}

export function CompanyProfileBadge({ profile, onEdit }: CompanyProfileBadgeProps) {
  const hasProfile = profile && profile.company_name

  return (
    <button
      onClick={onEdit}
      className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border bg-card/50 text-xs hover:bg-accent/50 transition-colors max-w-[180px]"
    >
      <Building2 className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
      <span className="truncate text-foreground">
        {hasProfile ? profile.company_name : "设置企业画像"}
      </span>
      <Pencil className="h-3 w-3 text-muted-foreground shrink-0" />
    </button>
  )
}
