import { useState, useEffect } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { creationApi, companyApi } from "@/lib/api"
import { toast } from "sonner"
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription } from "@/components/ui/sheet"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"

interface CompanyProfileEditorProps {
  open: boolean
  onClose: () => void
  profile?: any
  onSave: () => void
}

const FIELDS = [
  { key: "company_name", label: "企业名称", placeholder: "如：XX科技有限公司" },
  { key: "industry", label: "所属行业", placeholder: "如：电商、教育、餐饮..." },
  { key: "products", label: "主要产品/服务", placeholder: "如：智能家居产品、在线课程..." },
  { key: "target_audience", label: "目标客户群", placeholder: "如：25-35岁女性、中小企业主..." },
  { key: "brand_tone", label: "品牌调性", placeholder: "如：专业、亲和、年轻化..." },
  { key: "core_values", label: "核心卖点", placeholder: "如：性价比高、技术领先..." },
  { key: "extra_info", label: "其他补充", placeholder: "其他需要AI了解的信息..." },
] as const

export function CompanyProfileEditor({ open, onClose, profile, onSave }: CompanyProfileEditorProps) {
  const queryClient = useQueryClient()
  const [form, setForm] = useState<Record<string, string>>({})

  useEffect(() => {
    if (open && profile) {
      const data: Record<string, string> = {}
      for (const f of FIELDS) {
        data[f.key] = profile[f.key] ?? ""
      }
      setForm(data)
    } else if (open) {
      setForm({})
    }
  }, [open, profile])

  const mutation = useMutation({
    mutationFn: (data: Record<string, string>) => companyApi.updateProfile(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["company-profile"] })
      toast.success("企业画像已保存")
      onSave()
      onClose()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const handleSubmit = () => {
    if (!form.company_name?.trim()) {
      toast.error("请填写企业名称")
      return
    }
    mutation.mutate(form)
  }

  return (
    <Sheet open={open} onOpenChange={(v) => !v && onClose()}>
      <SheetContent side="right" className="overflow-y-auto p-6">
        <SheetHeader className="mb-4">
          <SheetTitle>企业画像</SheetTitle>
          <SheetDescription>设置企业信息，AI将根据这些信息调整文案风格</SheetDescription>
        </SheetHeader>

        <div className="space-y-4">
          {FIELDS.map((f) => (
            <div key={f.key} className="space-y-1.5">
              <Label className="text-xs">{f.label}</Label>
              {f.key === "extra_info" || f.key === "core_values" ? (
                <textarea
                  value={form[f.key] ?? ""}
                  onChange={(e) => setForm((prev) => ({ ...prev, [f.key]: e.target.value }))}
                  placeholder={f.placeholder}
                  rows={3}
                  className="w-full px-3 py-2 rounded-md border bg-card text-sm resize-none focus:outline-none focus:ring-1 focus:ring-primary"
                />
              ) : (
                <input
                  value={form[f.key] ?? ""}
                  onChange={(e) => setForm((prev) => ({ ...prev, [f.key]: e.target.value }))}
                  placeholder={f.placeholder}
                  className="w-full h-9 px-3 rounded-md border bg-card text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                />
              )}
            </div>
          ))}
        </div>

        <div className="flex justify-end gap-2 mt-6 pt-4 border-t">
          <Button variant="outline" size="sm" onClick={onClose}>取消</Button>
          <Button size="sm" onClick={handleSubmit} disabled={mutation.isPending}>
            {mutation.isPending ? "保存中..." : "保存"}
          </Button>
        </div>
      </SheetContent>
    </Sheet>
  )
}
