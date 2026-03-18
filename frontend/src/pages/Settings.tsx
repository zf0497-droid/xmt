import { useState, useEffect } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { Card, CardHeader, CardTitle, CardContent, CardDescription } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { settingsApi } from "@/lib/api"
import { toast } from "sonner"
import { Save, Play, Square, RotateCcw, Loader2, Brain, Mic, Target, Plus, Trash2, Edit2, X, Cookie, Shield, ShieldAlert, ShieldCheck, RefreshCw, Globe, Wifi, WifiOff, Bot, Zap, Check, ChevronDown, ChevronRight, Eye, EyeOff, Copy } from "lucide-react"
import { Switch } from "@/components/ui/switch"
import { Label } from "@/components/ui/label"
import { cn } from "@/lib/utils"

interface IntentionConfig {
  id: number
  industry: string
  intention_keywords: string[]
  is_active: boolean
}

export default function Settings() {
  const queryClient = useQueryClient()
  // AI Providers (LLM + ASR + Video + Image unified)
  const [providers, setProviders] = useState<any[]>([])
  const [editingProvider, setEditingProvider] = useState<any | null>(null)
  const [showAddProvider, setShowAddProvider] = useState(false)
  const [newProvider, setNewProvider] = useState({ name: "", protocol: "openai", api_key: "", base_url: "", model: "", service_type: "llm" })
  const [testingProvider, setTestingProvider] = useState<string | null>(null)
  const [testResults, setTestResults] = useState<Record<string, { success: boolean; response?: string; error?: string }>>({})
  const [visibleKeys, setVisibleKeys] = useState<Set<string>>(new Set())
  const [testingAdhoc, setTestingAdhoc] = useState(false)
  const [adhocTestResult, setAdhocTestResult] = useState<{ success: boolean; response?: string; error?: string } | null>(null)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editKeywords, setEditKeywords] = useState("")
  const [newIndustry, setNewIndustry] = useState("")
  const [newKeywords, setNewKeywords] = useState("")
  // Proxy
  const [proxyUrl, setProxyUrl] = useState("")
  const [proxyEnabled, setProxyEnabled] = useState(false)
  const [proxyTesting, setProxyTesting] = useState(false)
  const [proxyTestResult, setProxyTestResult] = useState<{ success: boolean; message?: string; error?: string } | null>(null)
  // Cookie策略
  const [cookieStrategy, setCookieStrategy] = useState("guest_first")
  const [guestPoolSize, setGuestPoolSize] = useState(20)
  const [guestRefreshing, setGuestRefreshing] = useState(false)
  const [cookieTab, setCookieTab] = useState<"auto" | "user">("auto")
  // Cookie Pool
  const [newCookieLabel, setNewCookieLabel] = useState("")
  const [newCookieValue, setNewCookieValue] = useState("")
  const [newCookiePhone, setNewCookiePhone] = useState("")
  const [editingCookieId, setEditingCookieId] = useState<number | null>(null)
  const [editCookieValue, setEditCookieValue] = useState("")
  // 爬取限流（已移至 PipelinePanel）

  const { data: settings } = useQuery({
    queryKey: ["settings"],
    queryFn: settingsApi.get,
  })

  const { data: intentionConfigs } = useQuery({
    queryKey: ["intention-configs"],
    queryFn: async () => {
      const res = await fetch("/api/intention-configs")
      return res.json() as Promise<IntentionConfig[]>
    },
  })

  // Cookie Pool queries
  const { data: cookiePool, refetch: refetchPool } = useQuery({
    queryKey: ["cookie-pool"],
    queryFn: settingsApi.cookiePool,
  })

  const { data: guestStatus, refetch: refetchGuest } = useQuery({
    queryKey: ["guest-cookie-status"],
    queryFn: settingsApi.guestCookieStatus,
    refetchInterval: 30000,
  })

  const addCookie = useMutation({
    mutationFn: (data: { label: string; cookie: string; phone?: string }) =>
      settingsApi.addCookieToPool(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["cookie-pool"] })
      setNewCookieLabel("")
      setNewCookieValue("")
      setNewCookiePhone("")
      toast.success("Cookie 已添加到池")
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const updatePoolCookie = useMutation({
    mutationFn: ({ id, data }: { id: number; data: any }) =>
      settingsApi.updateCookieInPool(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["cookie-pool"] })
      setEditingCookieId(null)
      setEditCookieValue("")
      toast.success("Cookie 已更新")
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const deletePoolCookie = useMutation({
    mutationFn: (id: number) => settingsApi.deleteCookieFromPool(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["cookie-pool"] })
      toast.success("Cookie 已删除")
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const resetPool = useMutation({
    mutationFn: () => settingsApi.resetCookiePool(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["cookie-pool"] })
      toast.success("Cookie 池状态已重置")
    },
  })

  useEffect(() => {
    if (settings) {
      setProviders(settings.llm_providers || [])
      setProxyUrl(settings.proxy_url || "")
      setProxyEnabled(settings.proxy_enabled || false)
      setCookieStrategy(settings.cookie_strategy || "guest_first")
      setGuestPoolSize(settings.guest_cookie_pool_size || 20)
    }
  }, [settings])

  // LLM Provider mutations
  const addProviderMut = useMutation({
    mutationFn: (data: typeof newProvider) => settingsApi.createLlmProvider(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings"] })
      setShowAddProvider(false)
      setNewProvider({ name: "", protocol: "openai", api_key: "", base_url: "", model: "", service_type: "llm" })
      toast.success("供应商已添加")
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const updateProviderMut = useMutation({
    mutationFn: ({ id, data }: { id: string; data: any }) => settingsApi.updateLlmProvider(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings"] })
      setEditingProvider(null)
      toast.success("供应商已更新")
    },
    onError: (err: Error) => toast.error(err.message),
  })

  const deleteProviderMut = useMutation({
    mutationFn: (id: string) => settingsApi.deleteLlmProvider(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings"] })
      toast.success("供应商已删除")
    },
    onError: (err: Error) => toast.error(err.message),
  })


  const handleTestProvider = async (providerId: string) => {
    setTestingProvider(providerId)
    try {
      const result = await settingsApi.testLlm(providerId)
      setTestResults(prev => ({ ...prev, [providerId]: result }))
      if (result.success) {
        toast.success(`测试成功: ${result.response?.slice(0, 50)}`)
      } else {
        toast.error(`测试失败: ${result.error}`)
      }
    } catch (err: any) {
      setTestResults(prev => ({ ...prev, [providerId]: { success: false, error: err.message } }))
      toast.error(err.message)
    } finally {
      setTestingProvider(null)
    }
  }

  const toggleKeyVisibility = (id: string) => {
    setVisibleKeys(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text).then(() => toast.success("已复制")).catch(() => toast.error("复制失败"))
  }

  const handleTestAdhoc = async (config: { protocol: string; api_key: string; base_url: string; model: string; service_type?: string }) => {
    if (!config.api_key || !config.model) {
      toast.error("请先填写 API Key 和模型")
      return
    }
    setTestingAdhoc(true)
    setAdhocTestResult(null)
    try {
      const result = await settingsApi.testLlmAdhoc(config)
      setAdhocTestResult(result)
      if (result.success) toast.success(`测试成功: ${result.response?.slice(0, 50)}`)
      else toast.error(`测试失败: ${result.error}`)
    } catch (err: any) {
      setAdhocTestResult({ success: false, error: err.message })
      toast.error(err.message)
    } finally {
      setTestingAdhoc(false)
    }
  }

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

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">设置</h1>
        <p className="text-sm text-muted-foreground mt-1">配置系统参数</p>
      </div>
      {/* Cookie 池管理（统一卡片） */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Cookie className="h-5 w-5" />
            Cookie 池管理
          </CardTitle>
          <CardDescription>
            所有Cookie轮换使用，自动Cookie零风险，用户Cookie数据更全
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* 采集策略 */}
          <div className="space-y-3">
            <label className="text-sm font-medium">采集优先级</label>
            <div className="grid grid-cols-2 gap-3">
              <button
                className={cn(
                  "p-3 rounded-lg border-2 text-left transition-all",
                  cookieStrategy === "guest_first"
                    ? "border-green-500 bg-green-50 dark:bg-green-950"
                    : "border-muted hover:border-muted-foreground/30"
                )}
                onClick={() => setCookieStrategy("guest_first")}
              >
                <div className="flex items-center gap-2 mb-1">
                  <Bot className="h-4 w-4 text-green-500" />
                  <span className="font-medium text-sm">自动优先</span>
                  <Badge variant="default" className="text-xs">推荐</Badge>
                </div>
                <p className="text-xs text-muted-foreground">
                  优先使用自动生成的Cookie，零封号风险，适合大量采集
                </p>
              </button>
              <button
                className={cn(
                  "p-3 rounded-lg border-2 text-left transition-all",
                  cookieStrategy === "real_first"
                    ? "border-blue-500 bg-blue-50 dark:bg-blue-950"
                    : "border-muted hover:border-muted-foreground/30"
                )}
                onClick={() => setCookieStrategy("real_first")}
              >
                <div className="flex items-center gap-2 mb-1">
                  <Cookie className="h-4 w-4 text-blue-500" />
                  <span className="font-medium text-sm">用户优先</span>
                </div>
                <p className="text-xs text-muted-foreground">
                  优先使用用户Cookie，数据更完整，但有封号风险
                </p>
              </button>
            </div>
            <Button
              size="sm"
              onClick={() => {
                settingsApi.update({
                  cookie_strategy: cookieStrategy,
                  guest_cookie_pool_size: guestPoolSize,
                }).then(() => {
                  toast.success("策略已保存")
                  queryClient.invalidateQueries({ queryKey: ["settings"] })
                  refetchGuest()
                }).catch((err: Error) => toast.error(err.message))
              }}
            >
              <Save className="h-4 w-4 mr-1" />
              保存策略
            </Button>
          </div>

          {/* Tab 切换 */}
          <div className="border-b flex">
            <button
              className={cn(
                "px-4 py-2 text-sm font-medium border-b-2 transition-colors",
                cookieTab === "auto"
                  ? "border-green-500 text-green-600 dark:text-green-400"
                  : "border-transparent text-muted-foreground hover:text-foreground"
              )}
              onClick={() => setCookieTab("auto")}
            >
              <Bot className="h-4 w-4 inline mr-1.5 -mt-0.5" />
              自动Cookie池
              {guestStatus && (
                <Badge variant="secondary" className="ml-2 text-xs">{guestStatus.available}/{guestStatus.target_size}</Badge>
              )}
            </button>
            <button
              className={cn(
                "px-4 py-2 text-sm font-medium border-b-2 transition-colors",
                cookieTab === "user"
                  ? "border-blue-500 text-blue-600 dark:text-blue-400"
                  : "border-transparent text-muted-foreground hover:text-foreground"
              )}
              onClick={() => setCookieTab("user")}
            >
              <Cookie className="h-4 w-4 inline mr-1.5 -mt-0.5" />
              用户Cookie池
              {cookiePool?.stats && (
                <Badge variant="secondary" className="ml-2 text-xs">{cookiePool.stats.monitor_available}/{cookiePool.stats.total}</Badge>
              )}
            </button>
          </div>

          {/* 自动Cookie池 Tab */}
          {cookieTab === "auto" && (
            <div className="space-y-3 pt-1">
              <div className="flex items-center justify-between">
                <Badge variant="outline" className="text-xs">自动生成游客Cookie · 被限流自动轮换 · 零封号风险</Badge>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={guestRefreshing}
                  onClick={() => {
                    setGuestRefreshing(true)
                    settingsApi.guestCookieRefresh().then(() => {
                      toast.success("自动Cookie池已刷新")
                      refetchGuest()
                      setGuestRefreshing(false)
                    }).catch((err: Error) => {
                      toast.error(err.message)
                      setGuestRefreshing(false)
                    })
                  }}
                >
                  {guestRefreshing ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <RefreshCw className="h-4 w-4 mr-1" />}
                  刷新池
                </Button>
              </div>

              <div className="flex items-center gap-3">
                <label className="text-xs text-muted-foreground whitespace-nowrap">池大小</label>
                <Input
                  type="number"
                  min={5}
                  max={100}
                  value={guestPoolSize}
                  onChange={(e) => setGuestPoolSize(Number(e.target.value))}
                  className="w-20 h-8 text-sm"
                />
                <span className="text-xs text-muted-foreground">
                  日均1万=10个，日均10万=30个
                </span>
              </div>

              {guestStatus && (
                <div className="p-3 rounded-lg bg-green-50/50 dark:bg-green-950/30 space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <Badge variant="default">{guestStatus.available} 可用</Badge>
                    {guestStatus.limited > 0 && <Badge variant="destructive">{guestStatus.limited} 限流中</Badge>}
                    <Badge variant="secondary">{guestStatus.pool_size}/{guestStatus.target_size}</Badge>
                    <span className="text-xs text-muted-foreground ml-auto">
                      已使用 {guestStatus.total_uses} 次
                      {guestStatus.oldest_age_minutes > 0 && ` · 最老 ${guestStatus.oldest_age_minutes} 分钟`}
                    </span>
                  </div>
                </div>
              )}
              {!guestStatus && (
                <div className="text-center text-muted-foreground py-4 text-sm">
                  自动Cookie池未初始化，请确认后端服务已启动
                </div>
              )}
            </div>
          )}

          {/* 用户Cookie池 Tab */}
          {cookieTab === "user" && (
            <div className="space-y-3 pt-1">
              <div className="flex items-center justify-between">
                <Badge variant="outline" className="text-xs">真实账号Cookie · 数据更完整 · 需注意封号风险</Badge>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => resetPool.mutate()}
                  disabled={resetPool.isPending}
                >
                  <RotateCcw className="h-4 w-4 mr-1" />
                  重置状态
                </Button>
              </div>

              {/* Cookie 列表 */}
              <div className="space-y-2">
                {cookiePool?.cookies?.map((c: any) => (
                  <div key={c.id} className="p-3 border rounded-lg">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        {c.is_active ? (
                          c.monitor_ok ? <ShieldCheck className="h-4 w-4 text-green-500" /> : <ShieldAlert className="h-4 w-4 text-yellow-500" />
                        ) : (
                          <Shield className="h-4 w-4 text-muted-foreground" />
                        )}
                        <div>
                          <span className="font-medium text-sm">{c.label || `Cookie #${c.id}`}</span>
                          {c.phone_masked && <span className="text-xs text-muted-foreground ml-2">{c.phone_masked}</span>}
                        </div>
                      </div>
                      <div className="flex items-center gap-1">
                        {c.search_ok && <Badge variant="outline" className="text-xs">搜索可用</Badge>}
                        {c.monitor_ok && <Badge variant="outline" className="text-xs">监控可用</Badge>}
                        {c.fail_count > 0 && <Badge variant="destructive" className="text-xs">失败{c.fail_count}次</Badge>}
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            if (editingCookieId === c.id) {
                              setEditingCookieId(null)
                            } else {
                              setEditingCookieId(c.id)
                              setEditCookieValue("")
                            }
                          }}
                        >
                          <Edit2 className="h-3 w-3" />
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => updatePoolCookie.mutate({
                            id: c.id,
                            data: { is_active: !c.is_active },
                          })}
                        >
                          {c.is_active ? <Square className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          className="text-destructive"
                          onClick={() => deletePoolCookie.mutate(c.id)}
                        >
                          <Trash2 className="h-3 w-3" />
                        </Button>
                      </div>
                    </div>
                    {c.cookie_preview && (
                      <p className="text-xs text-muted-foreground mt-1 font-mono">{c.cookie_preview}</p>
                    )}
                    {c.last_used_at && (
                      <p className="text-xs text-muted-foreground mt-1">最后使用: {new Date(c.last_used_at).toLocaleString()}</p>
                    )}
                    {editingCookieId === c.id && (
                      <div className="mt-2 space-y-2">
                        <Input
                          placeholder="粘贴新的 Cookie 值..."
                          value={editCookieValue}
                          onChange={(e) => setEditCookieValue(e.target.value)}
                          className="text-xs font-mono"
                        />
                        <div className="flex gap-2">
                          <Button
                            size="sm"
                            onClick={() => {
                              if (!editCookieValue.trim()) {
                                toast.error("请输入 Cookie 值")
                                return
                              }
                              updatePoolCookie.mutate({
                                id: c.id,
                                data: { cookie: editCookieValue.trim() },
                              })
                            }}
                            disabled={updatePoolCookie.isPending}
                          >
                            <Save className="h-3 w-3 mr-1" />
                            更新
                          </Button>
                          <Button size="sm" variant="ghost" onClick={() => setEditingCookieId(null)}>
                            取消
                          </Button>
                        </div>
                      </div>
                    )}
                  </div>
                ))}
                {(!cookiePool?.cookies || cookiePool.cookies.length === 0) && (
                  <div className="text-center text-muted-foreground py-3 text-sm">
                    暂无用户Cookie，可添加真实账号Cookie获取更完整数据
                  </div>
                )}
              </div>

              {/* 添加新 Cookie */}
              <div className="space-y-2 p-3 border rounded-lg bg-muted/30">
                <p className="text-sm font-medium">添加用户Cookie</p>
                <div className="grid grid-cols-2 gap-2">
                  <Input
                    placeholder="标签（如：主账号）"
                    value={newCookieLabel}
                    onChange={(e) => setNewCookieLabel(e.target.value)}
                  />
                  <Input
                    placeholder="手机号（可选）"
                    value={newCookiePhone}
                    onChange={(e) => setNewCookiePhone(e.target.value)}
                  />
                </div>
                <Input
                  placeholder="粘贴完整的 Cookie 字符串..."
                  value={newCookieValue}
                  onChange={(e) => setNewCookieValue(e.target.value)}
                  className="text-xs font-mono"
                />
                <Button
                  size="sm"
                  onClick={() => {
                    if (!newCookieLabel.trim()) {
                      toast.error("请填写标签")
                      return
                    }
                    if (!newCookieValue.trim()) {
                      toast.error("请粘贴 Cookie")
                      return
                    }
                    addCookie.mutate({
                      label: newCookieLabel.trim(),
                      cookie: newCookieValue.trim(),
                      phone: newCookiePhone.trim() || undefined,
                    })
                  }}
                  disabled={addCookie.isPending}
                >
                  <Plus className="h-4 w-4 mr-1" />
                  添加到池
                </Button>
                <p className="text-xs text-muted-foreground">
                  多个Cookie轮换可降低被限流概率。建议 3-5 个不同账号。
                </p>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* 网络代理 */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Globe className="h-5 w-5" />
            网络代理
          </CardTitle>
          <CardDescription>
            配置代理服务器，解决 IP 被封或网络限制问题
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center justify-between">
            <Label htmlFor="proxy-switch" className="flex items-center gap-2">
              {proxyEnabled ? <Wifi className="h-4 w-4 text-green-500" /> : <WifiOff className="h-4 w-4 text-muted-foreground" />}
              {proxyEnabled ? "代理已启用" : "代理未启用"}
            </Label>
            <Switch
              id="proxy-switch"
              checked={proxyEnabled}
              onCheckedChange={setProxyEnabled}
            />
          </div>

          <div>
            <label className="text-sm font-medium">代理地址</label>
            <Input
              placeholder="socks5://127.0.0.1:1080 或 http://user:pass@proxy:8080"
              value={proxyUrl}
              onChange={(e) => setProxyUrl(e.target.value)}
              className="mt-1 font-mono text-sm"
            />
            <p className="text-xs text-muted-foreground mt-1">
              支持 HTTP/HTTPS/SOCKS5 代理。推荐使用隧道代理（如快代理），自动换 IP 防封。
            </p>
          </div>

          {proxyTestResult && (
            <div className={cn(
              "p-3 rounded-lg text-sm",
              proxyTestResult.success ? "bg-green-50 text-green-700 dark:bg-green-950 dark:text-green-300" : "bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300"
            )}>
              {proxyTestResult.success ? proxyTestResult.message : proxyTestResult.error}
            </div>
          )}

          <div className="flex gap-2 pt-2">
            <Button
              onClick={() => {
                settingsApi.update({ proxy_url: proxyUrl, proxy_enabled: proxyEnabled }).then(() => {
                  toast.success("代理设置已保存")
                  queryClient.invalidateQueries({ queryKey: ["settings"] })
                }).catch((err: Error) => toast.error(err.message))
              }}
            >
              <Save className="h-4 w-4 mr-2" />
              保存配置
            </Button>
            <Button
              variant="outline"
              disabled={proxyTesting}
              onClick={() => {
                setProxyTesting(true)
                setProxyTestResult(null)
                // 先保存再测试，确保测试用的是最新配置
                settingsApi.update({ proxy_url: proxyUrl, proxy_enabled: proxyEnabled }).then(() =>
                  settingsApi.testProxy()
                ).then((result) => {
                  setProxyTestResult(result)
                  setProxyTesting(false)
                }).catch((err: Error) => {
                  setProxyTestResult({ success: false, error: err.message })
                  setProxyTesting(false)
                })
              }}
            >
              {proxyTesting ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : <Globe className="h-4 w-4 mr-2" />}
              测试连通性
            </Button>
          </div>
        </CardContent>
      </Card>


      {/* AI 服务配置（LLM + ASR 统一卡片） */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Brain className="h-5 w-5" />
            AI 服务配置
          </CardTitle>
          <CardDescription>统一管理所有 AI 服务供应商（文字/语音/视频/图文）</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          {/* ── AI 供应商列表 ── */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <label className="text-sm font-medium">AI 供应商</label>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setShowAddProvider(!showAddProvider)}
                className="h-7 text-xs"
              >
                <Plus className="h-3 w-3 mr-1" />
                添加供应商
              </Button>
            </div>

            {/* 添加新供应商表单 */}
            {showAddProvider && (
              <div className="p-3 border rounded-lg bg-muted/30 space-y-3">
                <p className="text-sm font-medium">添加新供应商</p>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-xs text-muted-foreground">名称</label>
                    <Input
                      placeholder="如: GPT-4o / DashScope ASR"
                      value={newProvider.name}
                      onChange={(e) => setNewProvider({ ...newProvider, name: e.target.value })}
                      className="mt-0.5"
                    />
                  </div>
                  <div>
                    <label className="text-xs text-muted-foreground">服务类型</label>
                    <select
                      value={newProvider.service_type}
                      onChange={(e) => setNewProvider({ ...newProvider, service_type: e.target.value })}
                      className="w-full mt-0.5 h-9 px-3 rounded-md border bg-card text-sm focus:outline-none"
                    >
                      <option value="llm">文字 (LLM)</option>
                      <option value="asr">语音 (ASR)</option>
                      <option value="video">视频</option>
                      <option value="image">图文</option>
                    </select>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-xs text-muted-foreground">协议</label>
                    <select
                      value={newProvider.protocol}
                      onChange={(e) => setNewProvider({ ...newProvider, protocol: e.target.value })}
                      className="w-full mt-0.5 h-9 px-3 rounded-md border bg-card text-sm focus:outline-none"
                    >
                      <option value="openai">OpenAI 兼容</option>
                      <option value="anthropic">Anthropic 原生</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-muted-foreground">模型</label>
                    <Input
                      placeholder={newProvider.service_type === "asr" ? "fun-asr-realtime" : newProvider.protocol === "anthropic" ? "claude-sonnet-4-20250514" : "gpt-4o"}
                      value={newProvider.model}
                      onChange={(e) => setNewProvider({ ...newProvider, model: e.target.value })}
                      className="mt-0.5"
                    />
                  </div>
                </div>
                <div>
                  <label className="text-xs text-muted-foreground">API Key</label>
                  <div className="flex gap-1 mt-0.5">
                    <Input
                      type={visibleKeys.has("new") ? "text" : "password"}
                      placeholder="sk-..."
                      value={newProvider.api_key}
                      onChange={(e) => setNewProvider({ ...newProvider, api_key: e.target.value })}
                    />
                    <Button size="icon" variant="ghost" className="h-9 w-9 shrink-0" onClick={() => toggleKeyVisibility("new")}>
                      {visibleKeys.has("new") ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                    </Button>
                    <Button size="icon" variant="ghost" className="h-9 w-9 shrink-0" onClick={() => copyToClipboard(newProvider.api_key)} disabled={!newProvider.api_key}>
                      <Copy className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>
                <div>
                  <label className="text-xs text-muted-foreground">
                    Base URL
                    {newProvider.protocol === "anthropic" ? "（留空则使用 api.anthropic.com）" : "（留空使用默认地址）"}
                  </label>
                  <Input
                    placeholder={newProvider.service_type === "asr" ? "https://dashscope.aliyuncs.com/compatible-mode/v1" : newProvider.protocol === "anthropic" ? "https://api.anthropic.com" : "https://openrouter.ai/api/v1"}
                    value={newProvider.base_url}
                    onChange={(e) => setNewProvider({ ...newProvider, base_url: e.target.value })}
                    className="mt-0.5"
                  />
                </div>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    onClick={() => {
                      if (!newProvider.name.trim() || !newProvider.api_key.trim() || !newProvider.model.trim()) {
                        toast.error("请填写名称、API Key 和模型")
                        return
                      }
                      addProviderMut.mutate(newProvider)
                    }}
                    disabled={addProviderMut.isPending}
                  >
                    {addProviderMut.isPending ? <Loader2 className="h-3 w-3 mr-1 animate-spin" /> : <Plus className="h-3 w-3 mr-1" />}
                    添加
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => handleTestAdhoc({ protocol: newProvider.protocol, api_key: newProvider.api_key, base_url: newProvider.base_url, model: newProvider.model, service_type: newProvider.service_type })}
                    disabled={testingAdhoc || !newProvider.api_key || !newProvider.model}
                  >
                    {testingAdhoc ? <Loader2 className="h-3 w-3 mr-1 animate-spin" /> : <Zap className="h-3 w-3 mr-1" />}
                    测试
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => { setShowAddProvider(false); setAdhocTestResult(null) }}>
                    取消
                  </Button>
                </div>
                {adhocTestResult && (
                  <div className={cn("p-2 rounded text-xs", adhocTestResult.success ? "bg-green-500/10 text-green-600" : "bg-red-500/10 text-red-600")}>
                    {adhocTestResult.success ? `测试成功: ${adhocTestResult.response?.slice(0, 80)}` : `测试失败: ${adhocTestResult.error}`}
                  </div>
                )}
              </div>
            )}

            {/* 供应商列表 */}
            <div className="space-y-2">
              {providers.map((p: any) => (
                <div key={p.id} className="p-3 border rounded-lg hover:bg-accent/30 transition-colors">
                  {editingProvider?.id === p.id ? (
                    /* 编辑模式 */
                    <div className="space-y-2">
                      <div className="grid grid-cols-3 gap-2">
                        <div>
                          <label className="text-xs text-muted-foreground">名称</label>
                          <Input
                            value={editingProvider.name}
                            onChange={(e) => setEditingProvider({ ...editingProvider, name: e.target.value })}
                            className="mt-0.5"
                          />
                        </div>
                        <div>
                          <label className="text-xs text-muted-foreground">服务类型</label>
                          <select
                            value={editingProvider.service_type || "llm"}
                            onChange={(e) => setEditingProvider({ ...editingProvider, service_type: e.target.value })}
                            className="w-full mt-0.5 h-9 px-3 rounded-md border bg-card text-sm focus:outline-none"
                          >
                            <option value="llm">文字 (LLM)</option>
                            <option value="asr">语音 (ASR)</option>
                            <option value="video">视频</option>
                            <option value="image">图文</option>
                          </select>
                        </div>
                        <div>
                          <label className="text-xs text-muted-foreground">协议</label>
                          <select
                            value={editingProvider.protocol}
                            onChange={(e) => setEditingProvider({ ...editingProvider, protocol: e.target.value })}
                            className="w-full mt-0.5 h-9 px-3 rounded-md border bg-card text-sm focus:outline-none"
                          >
                            <option value="openai">OpenAI 兼容</option>
                            <option value="anthropic">Anthropic 原生</option>
                          </select>
                        </div>
                      </div>
                      <div className="grid grid-cols-2 gap-2">
                        <div>
                          <label className="text-xs text-muted-foreground">模型</label>
                          <Input
                            value={editingProvider.model}
                            onChange={(e) => setEditingProvider({ ...editingProvider, model: e.target.value })}
                            className="mt-0.5"
                          />
                        </div>
                        <div>
                          <label className="text-xs text-muted-foreground">API Key（留空不修改）</label>
                          <div className="flex gap-1 mt-0.5">
                            <Input
                              type={visibleKeys.has(`edit-${p.id}`) ? "text" : "password"}
                              placeholder="留空保持不变"
                              value={editingProvider._newApiKey || ""}
                              onChange={(e) => setEditingProvider({ ...editingProvider, _newApiKey: e.target.value })}
                            />
                            <Button size="icon" variant="ghost" className="h-9 w-9 shrink-0" onClick={() => toggleKeyVisibility(`edit-${p.id}`)}>
                              {visibleKeys.has(`edit-${p.id}`) ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                            </Button>
                            <Button size="icon" variant="ghost" className="h-9 w-9 shrink-0" onClick={() => copyToClipboard(editingProvider._newApiKey || "")} disabled={!editingProvider._newApiKey}>
                              <Copy className="h-3.5 w-3.5" />
                            </Button>
                          </div>
                        </div>
                      </div>
                      <div>
                        <label className="text-xs text-muted-foreground">Base URL</label>
                        <Input
                          value={editingProvider.base_url}
                          onChange={(e) => setEditingProvider({ ...editingProvider, base_url: e.target.value })}
                          className="mt-0.5"
                        />
                      </div>
                      <div className="flex gap-2">
                        <Button
                          size="sm"
                          onClick={() => {
                            const updates: any = {
                              name: editingProvider.name,
                              protocol: editingProvider.protocol,
                              model: editingProvider.model,
                              base_url: editingProvider.base_url,
                              service_type: editingProvider.service_type || "llm",
                            }
                            if (editingProvider._newApiKey) {
                              updates.api_key = editingProvider._newApiKey
                            }
                            updateProviderMut.mutate({ id: p.id, data: updates })
                          }}
                          disabled={updateProviderMut.isPending}
                        >
                          <Save className="h-3 w-3 mr-1" />
                          保存
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleTestProvider(p.id)}
                          disabled={testingProvider === p.id}
                        >
                          {testingProvider === p.id ? <Loader2 className="h-3 w-3 mr-1 animate-spin" /> : <Zap className="h-3 w-3 mr-1" />}
                          测试
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => setEditingProvider(null)}>
                          取消
                        </Button>
                      </div>
                    </div>
                  ) : (
                    /* 显示模式 */
                    <div>
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <span className="font-medium text-sm">{p.name || p.id}</span>
                          <Badge variant="outline" className="text-xs">
                            {{ llm: "文字", asr: "语音", video: "视频", image: "图文" }[p.service_type as string] || "文字"}
                          </Badge>
                          <Badge variant="outline" className="text-xs">
                            {p.protocol === "anthropic" ? "Anthropic" : "OpenAI"}
                          </Badge>
                          {p.api_key_set && (
                            <Badge variant="secondary" className="text-xs">
                              <Check className="h-3 w-3 mr-0.5" />
                              已配置
                            </Badge>
                          )}
                        </div>
                        <div className="flex items-center gap-1">
                          <Button
                            size="sm"
                            variant="ghost"
                            className="h-7 text-xs"
                            onClick={() => handleTestProvider(p.id)}
                            disabled={testingProvider === p.id}
                          >
                            {testingProvider === p.id ? <Loader2 className="h-3 w-3 animate-spin" /> : <Zap className="h-3 w-3" />}
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setEditingProvider({ ...p, _newApiKey: p.api_key || "" })}
                          >
                            <Edit2 className="h-3 w-3" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            className="text-destructive"
                            onClick={() => deleteProviderMut.mutate(p.id)}
                          >
                            <Trash2 className="h-3 w-3" />
                          </Button>
                        </div>
                      </div>
                      <div className="flex items-center gap-3 text-xs text-muted-foreground mt-1">
                        <span>模型: {p.model}</span>
                        {p.base_url && <span>URL: {p.base_url}</span>}
                        {p.api_key_masked && (
                          <span className="inline-flex items-center gap-1">
                            Key: {p.api_key_masked}
                            <button className="hover:text-foreground" onClick={() => copyToClipboard(p.api_key_masked)} title="复制脱敏 Key">
                              <Copy className="h-3 w-3" />
                            </button>
                          </span>
                        )}
                      </div>
                      {testResults[p.id] && (
                        <div className={cn(
                          "mt-2 p-2 rounded text-xs",
                          testResults[p.id].success
                            ? "bg-green-50 text-green-700 dark:bg-green-950 dark:text-green-300"
                            : "bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300"
                        )}>
                          {testResults[p.id].success
                            ? `测试成功: ${testResults[p.id].response?.slice(0, 80)}`
                            : `测试失败: ${testResults[p.id].error}`
                          }
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))}
              {providers.length === 0 && (
                <div className="text-center text-muted-foreground py-4 text-sm">
                  暂无供应商配置，请点击"添加供应商"
                </div>
              )}
            </div>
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

    </div>
  )
}
