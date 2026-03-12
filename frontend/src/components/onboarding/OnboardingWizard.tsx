/**
 * OnboardingWizard — First-time user setup wizard.
 *
 * Flow:
 *   Step 1: Choose industry template from marketplace
 *   Step 2: Customize goal keywords (pre-filled from template)
 *   Step 3: Configure conversion signal keywords
 *   Step 4: Done — system starts scoring and recommending
 *
 * Shown when no active DemandProfile exists or user has never dismissed the wizard.
 */

import { useState, useEffect } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { demandProfileApi } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { toast } from "sonner"
import { cn } from "@/lib/utils"
import {
  Sparkles, ChevronRight, ChevronLeft, Check, X, Plus, Rocket,
  Home, GraduationCap, Palette, Lightbulb, MapPin, ShoppingCart, Factory, Settings2,
} from "lucide-react"

const TEMPLATE_ICONS: Record<string, any> = {
  home_decoration: Home,
  education: GraduationCap,
  beauty: Palette,
  knowledge_ip: Lightbulb,
  local_business: MapPin,
  ecommerce: ShoppingCart,
  b2b_industrial: Factory,
}

interface Props {
  onComplete: () => void
  onSkip: () => void
}

export default function OnboardingWizard({ onComplete, onSkip }: Props) {
  const queryClient = useQueryClient()
  const [step, setStep] = useState(1)
  const [selectedTemplateId, setSelectedTemplateId] = useState("")
  const [goalKeywords, setGoalKeywords] = useState<string[]>([])
  const [conversionKeywords, setConversionKeywords] = useState<string[]>([])
  const [newKw, setNewKw] = useState("")
  const [newConvKw, setNewConvKw] = useState("")

  const { data: templates } = useQuery({
    queryKey: ["demand-templates"],
    queryFn: demandProfileApi.listTemplates,
  })

  // When template selected, populate keywords
  useEffect(() => {
    if (!selectedTemplateId || !templates) return
    const tpl = templates.find((t: any) => t.template_id === selectedTemplateId)
    if (tpl) {
      setGoalKeywords(tpl.goal_keywords || [])
      setConversionKeywords(tpl.conversion_keywords || [])
    }
  }, [selectedTemplateId, templates])

  const importMut = useMutation({
    mutationFn: async () => {
      const tpl = templates?.find((t: any) => t.template_id === selectedTemplateId)
      const profile = await demandProfileApi.importTemplate(
        selectedTemplateId,
        true,
        tpl?.content_focus
      )
      if (profile?.id) {
        await demandProfileApi.update(profile.id, {
          goal_keywords: goalKeywords,
          conversion_keywords: conversionKeywords,
        })
      }
      return profile
    },
    onSuccess: () => {
      toast.success("配置完成！系统开始智能推荐")
      queryClient.invalidateQueries({ queryKey: ["demand-profiles"] })
      queryClient.invalidateQueries({ queryKey: ["demand-profile-active"] })
      onComplete()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const addKeyword = (list: string[], setList: (v: string[]) => void, value: string, setValue: (v: string) => void) => {
    const v = value.trim()
    if (v && !list.includes(v)) setList([...list, v])
    setValue("")
  }

  const removeKeyword = (list: string[], setList: (v: string[]) => void, index: number) => {
    setList(list.filter((_, i) => i !== index))
  }

  return (
    <div className="fixed inset-0 z-50 bg-background/95 backdrop-blur-sm flex items-center justify-center">
      <div className="w-full max-w-2xl mx-4">
        {/* Progress */}
        <div className="flex items-center justify-center gap-2 mb-8">
          {[1, 2, 3, 4].map(s => (
            <div key={s} className="flex items-center gap-2">
              <div className={cn(
                "w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium transition-colors",
                s < step ? "bg-primary text-primary-foreground" :
                s === step ? "bg-primary/20 text-primary border-2 border-primary" :
                "bg-muted text-muted-foreground"
              )}>
                {s < step ? <Check className="h-4 w-4" /> : s}
              </div>
              {s < 4 && <div className={cn("w-12 h-0.5 rounded", s < step ? "bg-primary" : "bg-muted")} />}
            </div>
          ))}
        </div>

        <div className="bg-card border rounded-2xl shadow-lg overflow-hidden">
          {/* Step 1: Choose template */}
          {step === 1 && (
            <div className="p-8">
              <div className="text-center mb-6">
                <Sparkles className="h-10 w-10 text-primary mx-auto mb-3" />
                <h2 className="text-xl font-bold">欢迎使用智能爆款素材制造机</h2>
                <p className="text-sm text-muted-foreground mt-2">选择最接近你行业的模板，快速开始</p>
              </div>
              <div className="grid grid-cols-2 gap-3">
                {templates?.map((tpl: any) => {
                  const Icon = TEMPLATE_ICONS[tpl.template_id] || Settings2
                  return (
                    <button
                      key={tpl.template_id}
                      onClick={() => setSelectedTemplateId(tpl.template_id)}
                      className={cn(
                        "flex items-start gap-3 p-4 border rounded-xl text-left transition-all",
                        selectedTemplateId === tpl.template_id
                          ? "border-primary bg-primary/5 ring-2 ring-primary/20"
                          : "hover:bg-accent/50"
                      )}
                    >
                      <Icon className="h-5 w-5 text-primary mt-0.5 shrink-0" />
                      <div>
                        <div className="text-sm font-medium">{tpl.name}</div>
                        <div className="text-[10px] text-muted-foreground mt-0.5">
                          {tpl.goal_type} · {tpl.goal_keywords?.slice(0, 3).join(", ")}
                        </div>
                      </div>
                    </button>
                  )
                })}
              </div>
            </div>
          )}

          {/* Step 2: Customize goal keywords */}
          {step === 2 && (
            <div className="p-8">
              <h2 className="text-lg font-bold mb-1">调整目标关键词</h2>
              <p className="text-sm text-muted-foreground mb-4">这些关键词帮助系统找到与你业务相关的内容</p>
              <div className="flex flex-wrap gap-1.5 mb-3 min-h-[2rem]">
                {goalKeywords.map((kw, i) => (
                  <span key={i} className="inline-flex items-center gap-1 bg-primary/10 text-primary text-xs px-2 py-0.5 rounded-full">
                    {kw}
                    <X className="h-3 w-3 cursor-pointer hover:text-red-400" onClick={() => removeKeyword(goalKeywords, setGoalKeywords, i)} />
                  </span>
                ))}
              </div>
              <div className="flex gap-2">
                <Input
                  value={newKw}
                  onChange={(e) => setNewKw(e.target.value)}
                  placeholder="添加关键词..."
                  onKeyDown={(e) => e.key === "Enter" && addKeyword(goalKeywords, setGoalKeywords, newKw, setNewKw)}
                />
                <Button variant="outline" size="sm" onClick={() => addKeyword(goalKeywords, setGoalKeywords, newKw, setNewKw)}>
                  <Plus className="h-4 w-4" />
                </Button>
              </div>
            </div>
          )}

          {/* Step 3: Conversion keywords */}
          {step === 3 && (
            <div className="p-8">
              <h2 className="text-lg font-bold mb-1">确认转化信号词</h2>
              <p className="text-sm text-muted-foreground mb-4">系统会在评论区中检测这些词来判断转化效果</p>
              <div className="flex flex-wrap gap-1.5 mb-3 min-h-[2rem]">
                {conversionKeywords.map((kw, i) => (
                  <span key={i} className="inline-flex items-center gap-1 bg-amber-500/10 text-amber-400 text-xs px-2 py-0.5 rounded-full">
                    {kw}
                    <X className="h-3 w-3 cursor-pointer hover:text-red-400" onClick={() => removeKeyword(conversionKeywords, setConversionKeywords, i)} />
                  </span>
                ))}
              </div>
              <div className="flex gap-2">
                <Input
                  value={newConvKw}
                  onChange={(e) => setNewConvKw(e.target.value)}
                  placeholder="添加转化信号词..."
                  onKeyDown={(e) => e.key === "Enter" && addKeyword(conversionKeywords, setConversionKeywords, newConvKw, setNewConvKw)}
                />
                <Button variant="outline" size="sm" onClick={() => addKeyword(conversionKeywords, setConversionKeywords, newConvKw, setNewConvKw)}>
                  <Plus className="h-4 w-4" />
                </Button>
              </div>
            </div>
          )}

          {/* Step 4: Done */}
          {step === 4 && (
            <div className="p-8 text-center">
              <div className="w-16 h-16 rounded-full bg-green-500/10 flex items-center justify-center mx-auto mb-4">
                <Rocket className="h-8 w-8 text-green-400" />
              </div>
              <h2 className="text-xl font-bold mb-2">配置完成！</h2>
              <p className="text-sm text-muted-foreground mb-4">
                系统将立即开始按你的需求评分和推荐内容。<br />
                你可以随时在「设置 → 需求模板」中调整配置。
              </p>
              <div className="flex flex-wrap justify-center gap-2 mb-6">
                {goalKeywords.slice(0, 5).map((kw, i) => <Badge key={i} variant="secondary">{kw}</Badge>)}
              </div>
            </div>
          )}

          {/* Footer navigation */}
          <div className="flex items-center justify-between px-8 py-4 border-t bg-muted/30">
            <div>
              {step > 1 ? (
                <Button variant="ghost" size="sm" onClick={() => setStep(step - 1)}>
                  <ChevronLeft className="h-4 w-4 mr-1" />上一步
                </Button>
              ) : (
                <Button variant="ghost" size="sm" className="text-muted-foreground" onClick={onSkip}>
                  跳过引导
                </Button>
              )}
            </div>
            <div>
              {step < 4 ? (
                <Button
                  size="sm"
                  onClick={() => setStep(step + 1)}
                  disabled={step === 1 && !selectedTemplateId}
                >
                  下一步<ChevronRight className="h-4 w-4 ml-1" />
                </Button>
              ) : (
                <Button
                  size="sm"
                  onClick={() => importMut.mutate()}
                  disabled={importMut.isPending}
                >
                  <Rocket className="h-4 w-4 mr-1" />
                  {importMut.isPending ? "配置中..." : "开始使用"}
                </Button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
