import { useState, useEffect } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Card, CardHeader, CardTitle, CardContent, CardDescription } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { Slider } from "@/components/ui/slider"
import { settingsApi } from "@/lib/api"
import { toast } from "sonner"
import { Save, Play, Square, RotateCcw, Loader2, Brain, Mic, Target, Plus, Trash2, Edit2, X } from "lucide-react"
import { cn } from "@/lib/utils"

interface IntentionConfig {
  id: number
  industry: string
  intention_keywords: string[]
  is_active: boolean
}

export default function Settings() {
  const queryClient = useQueryClient()
  const [monitorNewVideoHours, setMonitorNewVideoHours] = useState(72)
  const [monitorGrowthHours, setMonitorGrowthHours] = useState(168)
  const [monitorNewInterval, setMonitorNewInterval] = useState(30)
  const [monitorGrowthInterval, setMonitorGrowthInterval] = useState(240)
  const [monitorStableInterval, setMonitorStableInterval] = useState(1440)
  const [monitorSniffInterval, setMonitorSniffInterval] = useState(30)
  const [llmApiKey, setLlmApiKey] = useState("")
  const [llmBaseUrl, setLlmBaseUrl] = useState("https://openrouter.ai/api/v1")
  const [llmModel, setLlmModel] = useState("anthropic/claude-sonnet-4")
  const [llmTesting, setLlmTesting] = useState(false)
  const [asrApiKey, setAsrApiKey] = useState("")
  const [asrModel, setAsrModel] = useState("fun-asr-realtime")
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editKeywords, setEditKeywords] = useState("")
  const [newIndustry, setNewIndustry] = useState("")
  const [newKeywords, setNewKeywords] = useState("")

  const { data: settings } = useQuery({
    queryKey: ["settings"],
    queryFn: settingsApi.get,
  })

  const { data: monitorStatus } = useQuery({
    queryKey: ["monitor-status"],
    queryFn: settingsApi.monitorStatus,
    refetchInterval: 5000,
  })

  const { data: intentionConfigs } = useQuery({
    queryKey: ["intention-configs"],
    queryFn: async () => {
      const res = await fetch("/api/intention-configs")
      return res.json() as Promise<IntentionConfig[]>
    },
  })

  const { data: authors } = useQuery({
    queryKey: ["authors", { monitoring_only: true }],
    queryFn: async () => {
      const res = await fetch("/api/authors?monitoring_only=true&page_size=100")
      const data = await res.json()
      return data.items || []
    },
  })

  useEffect(() => {
    if (settings) {
      setMonitorNewVideoHours(settings.monitor_new_video_hours || 72)
      setMonitorGrowthHours(settings.monitor_growth_hours || 168)
      setMonitorNewInterval(settings.monitor_new_interval || 30)
      setMonitorGrowthInterval(settings.monitor_growth_interval || 240)
      setMonitorStableInterval(settings.monitor_stable_interval || 1440)
      setMonitorSniffInterval(settings.monitor_sniff_interval || 30)
      setLlmApiKey(settings.llm_api_key || "")
      setLlmBaseUrl(settings.llm_base_url || "https://openrouter.ai/api/v1")
      setLlmModel(settings.llm_model || "anthropic/claude-sonnet-4")
      setAsrApiKey(settings.asr_api_key || "")
      setAsrModel(settings.asr_model || "fun-asr-realtime")
    }
  }, [settings])

  const saveMonitorSettings = useMutation({
    mutationFn: () => settingsApi.update({
      monitor_new_video_hours: monitorNewVideoHours,
      monitor_growth_hours: monitorGrowthHours,
      monitor_new_interval: monitorNewInterval,
      monitor_growth_interval: monitorGrowthInterval,
      monitor_stable_interval: monitorStableInterval,
      monitor_sniff_interval: monitorSniffInterval,
    }),
    onSuccess: () => toast.success("监控设置已保存"),
    onError: (err: Error) => toast.error(err.message),
  })

  const saveLlmSettings = useMutation({
    mutationFn: () => settingsApi.update({
      llm_api_key: llmApiKey,
      llm_base_url: llmBaseUrl,
      llm_model: llmModel,
    }),
    onSuccess: () => toast.success("LLM 设置已保存"),
    onError: (err: Error) => toast.error(err.message),
  })

  const testLlm = useMutation({
    mutationFn: () => settingsApi.testLlm(),
    onMutate: () => setLlmTesting(true),
    onSuccess: (data) => {
      toast.success(`LLM 测试成功: ${data.response}`)
      setLlmTesting(false)
    },
    onError: (err: Error) => {
      toast.error(`LLM 测试失败: ${err.message}`)
      setLlmTesting(false)
    },
  })

  const saveAsrSettings = useMutation({
    mutationFn: () => settingsApi.update({
      asr_api_key: asrApiKey,
      asr_model: asrModel,
    }),
    onSuccess: () => toast.success("语音识别设置已保存"),
    onError: (err: Error) => toast.error(err.message),
  })

  const startMonitor = useMutation({
    mutationFn: settingsApi.startMonitor,
    onSuccess: () => {
      toast.success("监控已启动")
      queryClient.invalidateQueries({ queryKey: ["monitor-status"] })
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const stopMonitor = useMutation({
    mutationFn: settingsApi.stopMonitor,
    onSuccess: () => {
      toast.success("监控已停止")
      queryClient.invalidateQueries({ queryKey: ["monitor-status"] })
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const createIntention = useMutation({
    mutationFn: async (data: { industry: string; intention_keywords: string[] }) => {
      const res = await fetch("/api/intention-configs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      })
      return res.json()
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["intention-configs"] })
      setNewIndustry("")
      setNewKeywords("")
      toast.success("创建成功")
    },
  })

  const updateIntention = useMutation({
    mutationFn: async ({ id, keywords }: { id: number; keywords: string[] }) => {
      const res = await fetch(`/api/intention-configs/${id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ intention_keywords: keywords }),
      })
      return res.json()
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["intention-configs"] })
      setEditingId(null)
      toast.success("更新成功")
    },
  })

  const deleteIntention = useMutation({
    mutationFn: async (id: number) => {
      const res = await fetch(`/api/intention-configs/${id}`, { method: "DELETE" })
      return res.json()
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["intention-configs"] })
      toast.success("删除成功")
    },
  })

  const updateAuthorIndustry = useMutation({
    mutationFn: async ({ authorId, industry }: { authorId: number; industry: string }) => {
      const res = await fetch(`/api/authors/${authorId}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ industry }),
      })
      return res.json()
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["authors"] })
      toast.success("行业设置已保存")
    },
  })

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">设置</h1>
        <p className="text-sm text-muted-foreground mt-1">配置系统参数</p>
      </div>
      {/* 监控设置 */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <RotateCcw className="h-5 w-5" />
            监控设置
          </CardTitle>
          <CardDescription>
            配置监控间隔和参数
            {monitorStatus && (
              <Badge variant={monitorStatus.running ? "default" : "secondary"} className="ml-2">
                {monitorStatus.running ? "运行中" : "已停止"}
              </Badge>
            )}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="space-y-4">
            <div>
              <label className="text-sm font-medium">新视频监控窗口（小时）</label>
              <div className="flex items-center gap-4 mt-2">
                <Slider
                  value={monitorNewVideoHours}
                  onChange={setMonitorNewVideoHours}
                  min={24}
                  max={168}
                  step={24}
                  className="flex-1"
                />
                <span className="text-sm w-12 text-right">{monitorNewVideoHours}h</span>
              </div>
            </div>

            <div>
              <label className="text-sm font-medium">增长期监控窗口（小时）</label>
              <div className="flex items-center gap-4 mt-2">
                <Slider
                  value={monitorGrowthHours}
                  onChange={setMonitorGrowthHours}
                  min={72}
                  max={336}
                  step={24}
                  className="flex-1"
                />
                <span className="text-sm w-12 text-right">{monitorGrowthHours}h</span>
              </div>
            </div>

            <div>
              <label className="text-sm font-medium">新视频监控间隔（分钟）</label>
              <div className="flex items-center gap-4 mt-2">
                <Slider
                  value={monitorNewInterval}
                  onChange={setMonitorNewInterval}
                  min={10}
                  max={120}
                  step={10}
                  className="flex-1"
                />
                <span className="text-sm w-12 text-right">{monitorNewInterval}m</span>
              </div>
            </div>

            <div>
              <label className="text-sm font-medium">增长期监控间隔（分钟）</label>
              <div className="flex items-center gap-4 mt-2">
                <Slider
                  value={monitorGrowthInterval}
                  onChange={setMonitorGrowthInterval}
                  min={60}
                  max={480}
                  step={30}
                  className="flex-1"
                />
                <span className="text-sm w-12 text-right">{monitorGrowthInterval}m</span>
              </div>
            </div>

            <div>
              <label className="text-sm font-medium">稳定期监控间隔（分钟）</label>
              <div className="flex items-center gap-4 mt-2">
                <Slider
                  value={monitorStableInterval}
                  onChange={setMonitorStableInterval}
                  min={360}
                  max={2880}
                  step={360}
                  className="flex-1"
                />
                <span className="text-sm w-12 text-right">{monitorStableInterval}m</span>
              </div>
            </div>

            <div>
              <label className="text-sm font-medium">嗅探间隔（分钟）</label>
              <div className="flex items-center gap-4 mt-2">
                <Slider
                  value={monitorSniffInterval}
                  onChange={setMonitorSniffInterval}
                  min={10}
                  max={120}
                  step={10}
                  className="flex-1"
                />
                <span className="text-sm w-12 text-right">{monitorSniffInterval}m</span>
              </div>
            </div>
          </div>

          <div className="flex gap-2 pt-4 border-t">
            <Button onClick={() => saveMonitorSettings.mutate()} disabled={saveMonitorSettings.isPending}>
              {saveMonitorSettings.isPending ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : <Save className="h-4 w-4 mr-2" />}
              保存设置
            </Button>
            {monitorStatus?.running ? (
              <Button variant="destructive" onClick={() => stopMonitor.mutate()} disabled={stopMonitor.isPending}>
                <Square className="h-4 w-4 mr-2" />
                停止监控
              </Button>
            ) : (
              <Button variant="default" onClick={() => startMonitor.mutate()} disabled={startMonitor.isPending}>
                <Play className="h-4 w-4 mr-2" />
                启动监控
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* LLM 配置 */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Brain className="h-5 w-5" />
            LLM 配置
          </CardTitle>
          <CardDescription>配置大语言模型用于内容分析</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div>
            <label className="text-sm font-medium">API Key</label>
            <Input
              type="password"
              placeholder="sk-..."
              value={llmApiKey}
              onChange={(e) => setLlmApiKey(e.target.value)}
              className="mt-1"
            />
          </div>

          <div>
            <label className="text-sm font-medium">Base URL</label>
            <Input
              placeholder="https://openrouter.ai/api/v1"
              value={llmBaseUrl}
              onChange={(e) => setLlmBaseUrl(e.target.value)}
              className="mt-1"
            />
          </div>

          <div>
            <label className="text-sm font-medium">模型</label>
            <Input
              placeholder="anthropic/claude-sonnet-4"
              value={llmModel}
              onChange={(e) => setLlmModel(e.target.value)}
              className="mt-1"
            />
          </div>

          <div className="flex gap-2 pt-2">
            <Button onClick={() => saveLlmSettings.mutate()} disabled={saveLlmSettings.isPending}>
              {saveLlmSettings.isPending ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : <Save className="h-4 w-4 mr-2" />}
              保存配置
            </Button>
            <Button variant="outline" onClick={() => testLlm.mutate()} disabled={llmTesting}>
              {llmTesting ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : <Brain className="h-4 w-4 mr-2" />}
              测试连接
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* 语音识别配置 */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Mic className="h-5 w-5" />
            语音识别配置
          </CardTitle>
          <CardDescription>配置语音识别服务用于文案提取</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div>
            <label className="text-sm font-medium">API Key</label>
            <Input
              type="password"
              placeholder="sk-..."
              value={asrApiKey}
              onChange={(e) => setAsrApiKey(e.target.value)}
              className="mt-1"
            />
          </div>

          <div>
            <label className="text-sm font-medium">模型</label>
            <Input
              placeholder="fun-asr-realtime"
              value={asrModel}
              onChange={(e) => setAsrModel(e.target.value)}
              className="mt-1"
            />
          </div>

          <div className="flex gap-2 pt-2">
            <Button onClick={() => saveAsrSettings.mutate()} disabled={saveAsrSettings.isPending}>
              {saveAsrSettings.isPending ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : <Save className="h-4 w-4 mr-2" />}
              保存配置
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* 意向配置 */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Target className="h-5 w-5" />
            意向关键词配置
          </CardTitle>
          <CardDescription>
            配置不同行业的意向关键词，用于评论意向分析
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* 新增配置 */}
          <div className="space-y-2 p-3 border rounded-lg bg-muted/30">
            <Input
              placeholder="行业名称（如：美妆）"
              value={newIndustry}
              onChange={(e) => setNewIndustry(e.target.value)}
            />
            <Input
              placeholder="意向关键词（用逗号分隔，如：多少钱,怎么买,链接）"
              value={newKeywords}
              onChange={(e) => setNewKeywords(e.target.value)}
            />
            <Button
              size="sm"
              onClick={() => {
                if (!newIndustry.trim() || !newKeywords.trim()) {
                  toast.error("请填写行业和关键词")
                  return
                }
                const keywords = newKeywords.split(/[,，\s]+/).filter(Boolean)
                createIntention.mutate({ industry: newIndustry.trim(), intention_keywords: keywords })
              }}
              disabled={createIntention.isPending}
            >
              <Plus className="h-4 w-4 mr-1" />
              添加配置
            </Button>
          </div>

          {/* 配置列表 */}
          <div className="space-y-2">
            {intentionConfigs?.map((config) => (
              <div key={config.id} className="p-3 border rounded-lg">
                <div className="flex items-start justify-between mb-2">
                  <div>
                    <h4 className="font-medium">{config.industry}</h4>
                    <p className="text-xs text-muted-foreground">{config.intention_keywords.length} 个关键词</p>
                  </div>
                  <div className="flex gap-1">
                    {editingId === config.id ? (
                      <>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            const keywords = editKeywords.split(/[,，\s]+/).filter(Boolean)
                            updateIntention.mutate({ id: config.id, keywords })
                          }}
                        >
                          <Save className="h-3 w-3" />
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => setEditingId(null)}>
                          <X className="h-3 w-3" />
                        </Button>
                      </>
                    ) : (
                      <>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            setEditingId(config.id)
                            setEditKeywords(config.intention_keywords.join(", "))
                          }}
                        >
                          <Edit2 className="h-3 w-3" />
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => deleteIntention.mutate(config.id)}
                        >
                          <Trash2 className="h-3 w-3" />
                        </Button>
                      </>
                    )}
                  </div>
                </div>
                {editingId === config.id ? (
                  <Input
                    value={editKeywords}
                    onChange={(e) => setEditKeywords(e.target.value)}
                    placeholder="用逗号分隔关键词"
                    className="text-sm"
                  />
                ) : (
                  <div className="flex flex-wrap gap-1">
                    {config.intention_keywords.map((kw, idx) => (
                      <Badge key={idx} variant="secondary" className="text-xs">
                        {kw}
                      </Badge>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* 博主行业设置 */}
      <Card>
        <CardHeader>
          <CardTitle>博主行业设置</CardTitle>
          <CardDescription>为监控的博主设置行业，用于意向评论分析</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {authors?.map((author: any) => (
              <div key={author.id} className="flex items-center justify-between p-3 border rounded-lg">
                <div className="flex items-center gap-3">
                  <img src={author.avatar_url} alt={author.nickname} className="w-10 h-10 rounded-full" />
                  <div>
                    <div className="font-medium">{author.nickname}</div>
                    <div className="text-xs text-muted-foreground">{author.follower_count} 粉丝</div>
                  </div>
                </div>
                <select
                  value={author.industry || ""}
                  onChange={(e) => updateAuthorIndustry.mutate({ authorId: author.id, industry: e.target.value })}
                  className="px-3 py-1 border rounded-md bg-background"
                >
                  <option value="">未设置</option>
                  {intentionConfigs?.map((config) => (
                    <option key={config.id} value={config.industry}>{config.industry}</option>
                  ))}
                </select>
              </div>
            ))}
            {!authors?.length && (
              <div className="text-center text-muted-foreground py-8">暂无监控中的博主</div>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
