import { useState, useEffect } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Dialog, DialogTrigger, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Switch } from "@/components/ui/switch"
import { Slider } from "@/components/ui/slider"
import { Badge } from "@/components/ui/badge"
import { viralConfigApi } from "@/lib/api"
import { formatCount } from "@/lib/utils"
import { toast } from "sonner"
import { BarChart3, Save, RotateCcw, Trash2 } from "lucide-react"

interface Props {
  authorId: number
  authorName: string
}

const DEFAULTS = {
  weight_engagement: 30,
  weight_velocity: 30,
  weight_relative: 25,
  weight_freshness: 15,
  interaction_weight_digg: 1.0,
  interaction_weight_comment: 3.0,
  interaction_weight_share: 5.0,
  interaction_weight_collect: 2.0,
  threshold_super_viral: 90,
  threshold_viral: 75,
  threshold_hot: 55,
  threshold_rising: 30,
  anomaly_detection: true,
  anomaly_spike_ratio: 5.0,
  anomaly_drop_ratio: 0.3,
}

export function AuthorViralConfigDialog({ authorId, authorName }: Props) {
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [useCustom, setUseCustom] = useState(false)
  const [vc, setVc] = useState({ ...DEFAULTS })

  const { data, refetch } = useQuery({
    queryKey: ["viral-config-author", authorId],
    queryFn: () => viralConfigApi.getAuthor(authorId),
    enabled: open,
  })

  useEffect(() => {
    if (data) {
      setUseCustom(data.has_custom)
      if (data.has_custom && data.config) {
        setVc({
          weight_engagement: data.config.weight_engagement ?? 30,
          weight_velocity: data.config.weight_velocity ?? 30,
          weight_relative: data.config.weight_relative ?? 25,
          weight_freshness: data.config.weight_freshness ?? 15,
          interaction_weight_digg: data.config.interaction_weight_digg ?? 1.0,
          interaction_weight_comment: data.config.interaction_weight_comment ?? 3.0,
          interaction_weight_share: data.config.interaction_weight_share ?? 5.0,
          interaction_weight_collect: data.config.interaction_weight_collect ?? 2.0,
          threshold_super_viral: data.config.threshold_super_viral ?? 90,
          threshold_viral: data.config.threshold_viral ?? 75,
          threshold_hot: data.config.threshold_hot ?? 55,
          threshold_rising: data.config.threshold_rising ?? 30,
          anomaly_detection: data.config.anomaly_detection ?? true,
          anomaly_spike_ratio: data.config.anomaly_spike_ratio ?? 5.0,
          anomaly_drop_ratio: data.config.anomaly_drop_ratio ?? 0.3,
        })
      } else if (data.effective) {
        // Use effective (global) config as starting point
        const eff = data.effective
        const iw = eff.interaction_weights || {}
        setVc({
          weight_engagement: eff.weights?.engagement ?? 30,
          weight_velocity: eff.weights?.velocity ?? 30,
          weight_relative: eff.weights?.relative ?? 25,
          weight_freshness: eff.weights?.freshness ?? 15,
          interaction_weight_digg: iw.digg ?? 1.0,
          interaction_weight_comment: iw.comment ?? 3.0,
          interaction_weight_share: iw.share ?? 5.0,
          interaction_weight_collect: iw.collect ?? 2.0,
          threshold_super_viral: eff.thresholds?.super_viral ?? 90,
          threshold_viral: eff.thresholds?.viral ?? 75,
          threshold_hot: eff.thresholds?.hot ?? 55,
          threshold_rising: eff.thresholds?.rising ?? 30,
          anomaly_detection: eff.anomaly?.enabled ?? true,
          anomaly_spike_ratio: eff.anomaly?.spike_ratio ?? 5.0,
          anomaly_drop_ratio: eff.anomaly?.drop_ratio ?? 0.3,
        })
      }
    }
  }, [data])

  const saveMutation = useMutation({
    mutationFn: () => viralConfigApi.updateAuthor(authorId, vc),
    onSuccess: (data: any) => {
      toast.success(data?.message || "作者指标配置已保存，正在后台重新评估该作者作品")
      refetch()
      // Delay then refresh viral-score-dependent queries after recalculation
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ["videos"] })
        queryClient.invalidateQueries({ queryKey: ["viral-ranking"] })
        queryClient.invalidateQueries({ queryKey: ["potential-ranking"] })
        queryClient.invalidateQueries({ queryKey: ["overview"] })
      }, 3000)
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const deleteMutation = useMutation({
    mutationFn: () => viralConfigApi.deleteAuthor(authorId),
    onSuccess: (data: any) => {
      toast.success(data?.message || "已恢复全局默认，正在后台重新评估")
      setUseCustom(false)
      refetch()
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const weightTotal = vc.weight_engagement + vc.weight_velocity + vc.weight_relative + vc.weight_freshness
  const baseline = data?.baseline

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="ghost" size="icon" className="h-7 w-7" title="指标设置">
          <BarChart3 className="h-3.5 w-3.5" />
        </Button>
      </DialogTrigger>
      <DialogContent className="max-w-xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>爆款指标设置 — {authorName}</DialogTitle>
          <DialogDescription>
            为该作者设置独立的爆款评分参数，或使用全局默认值
          </DialogDescription>
        </DialogHeader>

        {/* Author Baseline */}
        {baseline && baseline.video_count > 0 && (
          <div className="rounded-lg bg-muted/50 p-3 space-y-2">
            <p className="text-xs font-medium text-muted-foreground">作者历史基线 (近{baseline.video_count}条)</p>
            <div className="grid grid-cols-3 gap-3 text-center">
              <div>
                <p className="text-sm font-medium">{(baseline.avg_engagement_rate * 100).toFixed(1)}%</p>
                <p className="text-[10px] text-muted-foreground">平均互动率</p>
              </div>
              <div>
                <p className="text-sm font-medium">{(baseline.avg_velocity ?? baseline.avg_digg_velocity ?? 0).toFixed(0)}/h</p>
                <p className="text-[10px] text-muted-foreground">平均互动增速</p>
              </div>
              <div>
                <p className="text-sm font-medium">{(baseline.avg_play_rate * 100).toFixed(1)}%</p>
                <p className="text-[10px] text-muted-foreground">平均播放率</p>
              </div>
            </div>
          </div>
        )}

        {/* Toggle Custom vs Global */}
        <div className="flex items-center justify-between py-2">
          <div>
            <p className="text-sm font-medium">使用自定义配置</p>
            <p className="text-xs text-muted-foreground">
              {useCustom ? "使用针对该作者的独立配置" : "当前使用全局默认配置"}
            </p>
          </div>
          <Switch
            checked={useCustom}
            onCheckedChange={(checked) => {
              setUseCustom(checked)
              if (!checked && data?.has_custom) {
                deleteMutation.mutate()
              }
            }}
          />
        </div>

        {useCustom && (
          <div className="space-y-5">
            {/* Weights */}
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-medium">维度权重</h3>
                <span className={`text-xs ${weightTotal === 100 ? 'text-green-400' : 'text-orange-400'}`}>
                  总计: {weightTotal}%
                </span>
              </div>
              {[
                { key: "weight_engagement", label: "互动率", color: "text-rose-400" },
                { key: "weight_velocity", label: "增长速度", color: "text-amber-400" },
                { key: "weight_relative", label: "相对表现", color: "text-green-400" },
                { key: "weight_freshness", label: "新鲜度", color: "text-blue-400" },
              ].map(({ key, label, color }) => (
                <div key={key} className="space-y-1">
                  <div className="flex items-center justify-between">
                    <span className={`text-sm ${color}`}>{label}</span>
                    <span className="text-sm font-mono w-12 text-right">{(vc as any)[key]}%</span>
                  </div>
                  <Slider
                    value={(vc as any)[key]}
                    min={0}
                    max={60}
                    step={5}
                    onChange={(v) => setVc(prev => ({ ...prev, [key]: v }))}
                  />
                </div>
              ))}
            </div>

            {/* Interaction Weights */}
            <div className="space-y-3 pt-3 border-t">
              <div>
                <h3 className="text-sm font-medium">互动量权重</h3>
                <p className="text-[10px] text-muted-foreground">不同互动行为的价值权重</p>
              </div>
              {[
                { key: "interaction_weight_digg", label: "点赞", color: "text-rose-400" },
                { key: "interaction_weight_comment", label: "评论", color: "text-amber-400" },
                { key: "interaction_weight_share", label: "转发", color: "text-green-400" },
                { key: "interaction_weight_collect", label: "收藏", color: "text-purple-400" },
              ].map(({ key, label, color }) => (
                <div key={key} className="space-y-1">
                  <div className="flex items-center justify-between">
                    <span className={`text-sm ${color}`}>{label}</span>
                    <span className="text-sm font-mono w-12 text-right">{(vc as any)[key]}x</span>
                  </div>
                  <Slider
                    value={(vc as any)[key] * 10}
                    min={0}
                    max={100}
                    step={5}
                    onChange={(v) => setVc(prev => ({ ...prev, [key]: v / 10 }))}
                  />
                </div>
              ))}
            </div>

            {/* Thresholds */}
            <div className="space-y-2 pt-3 border-t">
              <h3 className="text-sm font-medium">等级阈值</h3>
              <div className="grid grid-cols-2 gap-2">
                {[
                  { key: "threshold_super_viral", label: "超级爆款", color: "text-rose-400" },
                  { key: "threshold_viral", label: "爆款", color: "text-orange-400" },
                  { key: "threshold_hot", label: "热门", color: "text-yellow-400" },
                  { key: "threshold_rising", label: "上升", color: "text-green-400" },
                ].map(({ key, label, color }) => (
                  <div key={key} className="flex items-center gap-2">
                    <span className={`text-xs w-16 ${color}`}>{label}</span>
                    <span className="text-xs text-muted-foreground">&ge;</span>
                    <Input
                      type="number"
                      className="w-16 h-7 text-xs text-center"
                      value={(vc as any)[key]}
                      min={0}
                      max={100}
                      onChange={(e) => setVc(prev => ({ ...prev, [key]: Number(e.target.value) }))}
                    />
                  </div>
                ))}
              </div>
            </div>

            {/* Anomaly */}
            <div className="space-y-2 pt-3 border-t">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-medium">异常检测</h3>
                <Switch
                  checked={vc.anomaly_detection}
                  onCheckedChange={(checked) => setVc(prev => ({ ...prev, anomaly_detection: checked }))}
                />
              </div>
              {vc.anomaly_detection && (
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="text-xs text-muted-foreground">突增倍数</label>
                    <Input
                      type="number"
                      className="w-full h-7 text-xs"
                      value={vc.anomaly_spike_ratio}
                      min={1}
                      max={50}
                      step={0.5}
                      onChange={(e) => setVc(prev => ({ ...prev, anomaly_spike_ratio: Number(e.target.value) }))}
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs text-muted-foreground">骤降比例</label>
                    <Input
                      type="number"
                      className="w-full h-7 text-xs"
                      value={vc.anomaly_drop_ratio}
                      min={0.01}
                      max={1}
                      step={0.05}
                      onChange={(e) => setVc(prev => ({ ...prev, anomaly_drop_ratio: Number(e.target.value) }))}
                    />
                  </div>
                </div>
              )}
            </div>

            {/* Actions */}
            <div className="flex justify-between pt-3 border-t">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setVc({ ...DEFAULTS })}
              >
                <RotateCcw className="h-3.5 w-3.5 mr-1" />
                重置
              </Button>
              <Button
                size="sm"
                onClick={() => saveMutation.mutate()}
                disabled={saveMutation.isPending}
              >
                <Save className="h-3.5 w-3.5 mr-1" />
                保存
              </Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
