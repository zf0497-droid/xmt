import React, { useState, useEffect, useCallback } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Play, Pause, SkipForward, X, RefreshCw, CheckCircle2, Clock, Power, Trash2, ChevronDown, ChevronRight, Save, Timer } from 'lucide-react';
import { Input } from '@/components/ui/input';
import { Switch } from '@/components/ui/switch';
import { toast } from 'sonner';
import { settingsApi } from '@/lib/api';

interface StageProgress {
  name: string;
  total: number;
  done: number;
  failed: number;
  pending: number;
  progress: number;
}

interface PipelineStatus {
  id: string;
  status: string;
  current_stage: number;
  stages: number[];
  author_count: number;
  author_filter: string;
  started_at: string;
  paused: boolean;
  completed_at?: string;
  stage_progress?: Record<number, StageProgress>;
  retrying_stage?: number | null;
  stage_messages?: Record<number, string>;
}

const STAGE_LABELS: Record<number, string> = {
  0: '关键词搜索',
  1: '博主基础数据',
  2: '作品列表',
  3: '作品互动数据',
  4: '评论内容',
};

interface AutoConfig {
  auto_enabled: boolean;
  auto_interval_minutes: number;
  auto_stages: number[];
  auto_author_filter: string;
}

export const PipelinePanel: React.FC = () => {
  const [pipelines, setPipelines] = useState<PipelineStatus[]>([]);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [detailCache, setDetailCache] = useState<Record<string, PipelineStatus>>({});
  const [loading, setLoading] = useState(false);
  const [starting, setStarting] = useState(false);
  const [filter, setFilter] = useState('monitoring');
  const [autoConfig, setAutoConfig] = useState<AutoConfig>({ auto_enabled: false, auto_interval_minutes: 30, auto_stages: [0,1,2,3,4], auto_author_filter: 'monitoring' });
  const [autoSaving, setAutoSaving] = useState(false);
  // 爬取控制中心
  const [showCrawlConfig, setShowCrawlConfig] = useState(false);
  const [crawlSaving, setCrawlSaving] = useState(false);
  const [requestDelayMin, setRequestDelayMin] = useState(8);
  const [requestDelayMax, setRequestDelayMax] = useState(10);
  const [requestBatchLimit, setRequestBatchLimit] = useState(100);
  const [requestBatchIntervalHours, setRequestBatchIntervalHours] = useState(12);
  const [requestBackoffMultiplier, setRequestBackoffMultiplier] = useState(2.0);
  const [requestBackoffMax, setRequestBackoffMax] = useState(120);
  const [crawlerMaxConcurrent, setCrawlerMaxConcurrent] = useState(5);
  const [searchMaxPages, setSearchMaxPages] = useState(15);
  const [searchMaxRetries, setSearchMaxRetries] = useState(3);
  const [searchRetryDelay, setSearchRetryDelay] = useState(2.0);
  const [searchCooldownBase, setSearchCooldownBase] = useState(5.0);
  const [searchCooldownMin, setSearchCooldownMin] = useState(3.0);
  const [searchCooldownMax, setSearchCooldownMax] = useState(20.0);
  const [searchPoolSize, setSearchPoolSize] = useState(3);
  const [searchAutoRefresh, setSearchAutoRefresh] = useState(false);
  const [backfillSyncBatchSize, setBackfillSyncBatchSize] = useState(20);
  const [backfillSyncBatchDelay, setBackfillSyncBatchDelay] = useState(3.0);

  const fetchPipelineDetail = useCallback(async (id: string) => {
    try {
      const res = await fetch(`/api/pipeline/${id}/status`);
      const data = await res.json();
      if (data && !data.error) {
        setDetailCache((prev) => ({ ...prev, [id]: data }));
      }
    } catch (e) {
      console.error('Failed to fetch pipeline detail:', e);
    }
  }, []);

  const fetchPipelines = useCallback(async () => {
    try {
      const res = await fetch('/api/pipeline/list');
      const data = await res.json();
      setPipelines(data);

      // Auto-expand and fetch detail for running/paused pipelines
      const active = data.find((p: PipelineStatus) => p.status === 'running' || p.status === 'paused');
      if (active) {
        setExpandedId((prev) => prev || active.id);
        await fetchPipelineDetail(active.id);
      }

      // Refresh detail for currently expanded pipeline
      setExpandedId((prev) => {
        if (prev) fetchPipelineDetail(prev);
        return prev;
      });
    } catch (e) {
      console.error('Failed to fetch pipelines:', e);
    }
  }, [fetchPipelineDetail]);

  const fetchAutoConfig = useCallback(async () => {
    try {
      const data = await settingsApi.getAutoPipeline();
      setAutoConfig(data);
    } catch (e) {
      console.error('Failed to fetch auto config:', e);
    }
    try {
      const s = await settingsApi.get();
      setRequestDelayMin(s.request_delay_min ?? 8);
      setRequestDelayMax(s.request_delay_max ?? 10);
      setRequestBatchLimit(s.request_batch_limit ?? 100);
      setRequestBatchIntervalHours(s.request_batch_interval_hours ?? 12);
      setRequestBackoffMultiplier(s.request_backoff_multiplier ?? 2.0);
      setRequestBackoffMax(s.request_backoff_max ?? 120);
      setCrawlerMaxConcurrent(s.crawler_max_concurrent ?? 5);
      setSearchMaxPages(s.search_max_pages ?? 15);
      setSearchMaxRetries(s.search_max_retries ?? 3);
      setSearchRetryDelay(s.search_retry_delay ?? 2.0);
      setSearchCooldownBase(s.search_cooldown_base ?? 5.0);
      setSearchCooldownMin(s.search_cooldown_min ?? 3.0);
      setSearchCooldownMax(s.search_cooldown_max ?? 20.0);
      setSearchPoolSize(s.search_pool_size ?? 3);
      setSearchAutoRefresh(s.search_auto_refresh ?? false);
      setBackfillSyncBatchSize(s.backfill_sync_batch_size ?? 20);
      setBackfillSyncBatchDelay(s.backfill_sync_batch_delay ?? 3.0);
    } catch (e) {
      console.error('Failed to fetch crawl settings:', e);
    }
  }, []);

  useEffect(() => {
    fetchPipelines();
    fetchAutoConfig();
    const interval = setInterval(fetchPipelines, 5000);
    return () => clearInterval(interval);
  }, [fetchPipelines, fetchAutoConfig]);

  const toggleAutoUpdate = async () => {
    setAutoSaving(true);
    try {
      const updated = await settingsApi.updateAutoPipeline({ auto_enabled: !autoConfig.auto_enabled });
      setAutoConfig(updated);
    } catch (e) {
      console.error('Failed to toggle auto update:', e);
    } finally {
      setAutoSaving(false);
    }
  };

  const updateInterval = async (minutes: number) => {
    setAutoSaving(true);
    try {
      const updated = await settingsApi.updateAutoPipeline({ auto_interval_minutes: minutes });
      setAutoConfig(updated);
    } catch (e) {
      console.error('Failed to update interval:', e);
    } finally {
      setAutoSaving(false);
    }
  };

  const startPipeline = async () => {
    setStarting(true);
    try {
      const res = await fetch('/api/pipeline/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ author_filter: filter, stages: autoConfig.auto_stages }),
      });
      await res.json();
      await fetchPipelines();
    } catch (e) {
      console.error('Failed to start pipeline:', e);
    } finally {
      setStarting(false);
    }
  };

  const pipelineAction = async (pipelineId: string, action: string) => {
    setLoading(true);
    try {
      await fetch(`/api/pipeline/${pipelineId}/${action}`, { method: 'POST' });
      await fetchPipelines();
    } catch (e) {
      console.error(`Failed to ${action} pipeline:`, e);
    } finally {
      setLoading(false);
    }
  };

  const toggleExpand = async (id: string) => {
    if (expandedId === id) {
      setExpandedId(null);
    } else {
      setExpandedId(id);
      if (!detailCache[id]) {
        await fetchPipelineDetail(id);
      }
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'running': return <RefreshCw className="h-4 w-4 animate-spin text-blue-500" />;
      case 'paused': return <Pause className="h-4 w-4 text-yellow-500" />;
      case 'completed': return <CheckCircle2 className="h-4 w-4 text-green-500" />;
      case 'cancelled': return <X className="h-4 w-4 text-red-500" />;
      default: return <Clock className="h-4 w-4 text-gray-400" />;
    }
  };

  const getStatusLabel = (status: string) => {
    const labels: Record<string, string> = {
      running: '运行中',
      paused: '已暂停',
      completed: '已完成',
      cancelled: '已取消',
    };
    return labels[status] || status;
  };

  const renderStageDetail = (pipeline: PipelineStatus) => {
    if (!pipeline.stage_progress) return null;
    return (
      <div className="space-y-2.5 mt-3">
        {pipeline.stages.map((stageNum) => {
          const stage = pipeline.stage_progress![stageNum];
          const skipMsg = pipeline.stage_messages?.[stageNum];
          const isSkipped = !!skipMsg;
          const isCurrent = stageNum === pipeline.current_stage;
          const isComplete = stage && stage.total > 0 && stage.pending === 0 && stage.done > 0;
          const isRetrying = isCurrent && pipeline.retrying_stage === stageNum && stage?.pending > 0;

          return (
            <div key={stageNum} className={`p-2.5 rounded-lg border ${
              isSkipped ? 'border-yellow-200 bg-yellow-50/30' :
              isCurrent ? 'border-blue-300 bg-blue-50/50' : 'border-gray-100'
            }`}>
              <div className="flex items-center justify-between mb-1">
                <div className="flex items-center gap-2">
                  <span className={`inline-flex items-center justify-center w-5 h-5 rounded-full text-[10px] font-bold ${
                    isSkipped ? 'bg-yellow-100 text-yellow-700' :
                    isComplete ? 'bg-green-100 text-green-700' :
                    isCurrent ? 'bg-blue-100 text-blue-700' :
                    'bg-gray-100 text-gray-500'
                  }`}>
                    {stageNum}
                  </span>
                  <span className="text-xs font-medium">{STAGE_LABELS[stageNum]}</span>
                  {isCurrent && !isSkipped && pipeline.status === 'running' && (
                    <RefreshCw className="h-3 w-3 animate-spin text-blue-500" />
                  )}
                  {isRetrying && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-700 font-medium">重试中</span>
                  )}
                  {isSkipped && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-yellow-100 text-yellow-700 font-medium">已跳过</span>
                  )}
                </div>
                <div className="text-xs text-muted-foreground">
                  {isSkipped ? (
                    <span className="text-yellow-600">{skipMsg}</span>
                  ) : stage && stage.total > 0 ? (
                    <>
                      {stage.done}/{stage.total}
                      {stage.failed > 0 && <span className="text-red-500 ml-1">({stage.failed} 失败)</span>}
                    </>
                  ) : (
                    '等待中'
                  )}
                </div>
              </div>
              {!isSkipped && stage && stage.total > 0 && (
                <div className="w-full bg-gray-200 rounded-full h-1.5">
                  <div
                    className={`h-1.5 rounded-full transition-all duration-500 ${
                      isComplete ? 'bg-green-500' :
                      isCurrent ? 'bg-blue-500' :
                      'bg-gray-400'
                    }`}
                    style={{ width: `${stage.progress}%` }}
                  />
                </div>
              )}
            </div>
          );
        })}
      </div>
    );
  };

  return (
    <div className="space-y-4">
      {/* Auto-update toggle */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex items-center justify-between">
            <CardTitle className="text-base">自动更新</CardTitle>
            <Button
              size="sm"
              variant={autoConfig.auto_enabled ? 'default' : 'outline'}
              onClick={toggleAutoUpdate}
              disabled={autoSaving}
            >
              <Power className="h-3.5 w-3.5 mr-1" />
              {autoConfig.auto_enabled ? '运行中' : '已关闭'}
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          <div className="flex items-center gap-4">
            <label className="text-sm text-muted-foreground">循环间隔</label>
            <select
              value={autoConfig.auto_interval_minutes}
              onChange={(e) => updateInterval(Number(e.target.value))}
              className="border rounded px-2 py-1 text-sm"
              disabled={autoSaving}
            >
              <option value={15}>15 分钟</option>
              <option value={30}>30 分钟</option>
              <option value={60}>60 分钟</option>
              <option value={120}>2 小时</option>
            </select>
          </div>
          <div className="mt-3 space-y-1.5">
            <label className="text-xs text-muted-foreground font-medium">执行阶段</label>
            <div className="flex flex-wrap gap-3">
              {[0, 1, 2, 3, 4].map((s) => (
                <label key={s} className="flex items-center gap-1.5 text-sm cursor-pointer">
                  <input
                    type="checkbox"
                    checked={autoConfig.auto_stages.includes(s)}
                    onChange={async () => {
                      const newStages = autoConfig.auto_stages.includes(s)
                        ? autoConfig.auto_stages.filter((x) => x !== s)
                        : [...autoConfig.auto_stages, s].sort();
                      setAutoSaving(true);
                      try {
                        const updated = await settingsApi.updateAutoPipeline({ auto_stages: newStages });
                        setAutoConfig(updated);
                      } finally {
                        setAutoSaving(false);
                      }
                    }}
                    className="w-3.5 h-3.5 cursor-pointer"
                    disabled={autoSaving}
                  />
                  <span className={autoConfig.auto_stages.includes(s) ? '' : 'text-muted-foreground line-through'}>
                    {STAGE_LABELS[s]}
                  </span>
                </label>
              ))}
            </div>
          </div>
          <p className="text-xs text-muted-foreground mt-2">
            {autoConfig.auto_enabled
              ? '管道将在每轮完成后自动开始下一轮'
              : '开启后，管道将自动循环运行，无需手动启动'}
          </p>

          {/* 爬取控制中心（折叠） */}
          <div className="mt-4 border-t pt-3">
            <button
              className="flex items-center gap-1.5 text-sm font-medium text-muted-foreground hover:text-foreground transition-colors w-full"
              onClick={() => setShowCrawlConfig(!showCrawlConfig)}
            >
              <Timer className="h-3.5 w-3.5" />
              爬取控制中心
              {showCrawlConfig ? <ChevronDown className="h-3.5 w-3.5 ml-auto" /> : <ChevronRight className="h-3.5 w-3.5 ml-auto" />}
            </button>
            {showCrawlConfig && (
              <div className="mt-3 space-y-4">

                {/* 请求频率 */}
                <div>
                  <p className="text-xs font-medium mb-1">请求频率</p>
                  <p className="text-[11px] text-muted-foreground mb-2">每次请求后的随机等待时间，模拟人工浏览</p>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="text-xs font-medium">最小间隔（秒）</label>
                      <Input type="number" min={1} max={60} step={0.5} value={requestDelayMin} onChange={(e) => setRequestDelayMin(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                      <p className="text-[11px] text-muted-foreground mt-0.5">建议 ≥ 8，低于 5 易触发风控</p>
                    </div>
                    <div>
                      <label className="text-xs font-medium">最大间隔（秒）</label>
                      <Input type="number" min={1} max={60} step={0.5} value={requestDelayMax} onChange={(e) => setRequestDelayMax(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                      <p className="text-[11px] text-muted-foreground mt-0.5">实际等待在最小~最大之间随机</p>
                    </div>
                  </div>
                </div>

                {/* 批次配额 */}
                <div className="border-t pt-3">
                  <p className="text-xs font-medium mb-1">批次配额</p>
                  <p className="text-[11px] text-muted-foreground mb-2">限制一段时间内的总请求数，用完自动暂停</p>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="text-xs font-medium">单批次上限（次）</label>
                      <Input type="number" min={10} max={500} value={requestBatchLimit} onChange={(e) => setRequestBatchLimit(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                    </div>
                    <div>
                      <label className="text-xs font-medium">批次周期（小时）</label>
                      <Input type="number" min={1} max={48} step={0.5} value={requestBatchIntervalHours} onChange={(e) => setRequestBatchIntervalHours(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                    </div>
                  </div>
                </div>

                {/* 失败退避 */}
                <div className="border-t pt-3">
                  <p className="text-xs font-medium mb-1">失败退避</p>
                  <p className="text-[11px] text-muted-foreground mb-2">请求失败时自动加大间隔，避免连续失败封号</p>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="text-xs font-medium">退避倍数</label>
                      <Input type="number" min={1.5} max={5} step={0.5} value={requestBackoffMultiplier} onChange={(e) => setRequestBackoffMultiplier(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                      <p className="text-[11px] text-muted-foreground mt-0.5">每次失败后间隔 × 此倍数</p>
                    </div>
                    <div>
                      <label className="text-xs font-medium">退避上限（秒）</label>
                      <Input type="number" min={10} max={600} step={10} value={requestBackoffMax} onChange={(e) => setRequestBackoffMax(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                      <p className="text-[11px] text-muted-foreground mt-0.5">退避间隔不超过此值</p>
                    </div>
                  </div>
                </div>

                {/* 并发控制 */}
                <div className="border-t pt-3">
                  <p className="text-xs font-medium mb-1">并发控制</p>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="text-xs font-medium">爬虫并发数</label>
                      <Input type="number" min={1} max={20} value={crawlerMaxConcurrent} onChange={(e) => setCrawlerMaxConcurrent(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                      <p className="text-[11px] text-muted-foreground mt-0.5">同时进行的爬取请求数</p>
                    </div>
                    <div>
                      <label className="text-xs font-medium">搜索并发池</label>
                      <Input type="number" min={1} max={10} value={searchPoolSize} onChange={(e) => setSearchPoolSize(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                      <p className="text-[11px] text-muted-foreground mt-0.5">搜索实例数量（Playwright）</p>
                    </div>
                  </div>
                </div>

                {/* 搜索行为 */}
                <div className="border-t pt-3">
                  <p className="text-xs font-medium mb-1">搜索行为</p>
                  <div className="flex items-center justify-between mb-2">
                    <div>
                      <label className="text-xs font-medium">搜索后自动刷新博主数据</label>
                      <p className="text-[11px] text-muted-foreground">关闭后搜索只入库，不触发额外爬取</p>
                    </div>
                    <Switch checked={searchAutoRefresh} onCheckedChange={setSearchAutoRefresh} />
                  </div>
                  <div className="grid grid-cols-3 gap-3">
                    <div>
                      <label className="text-xs font-medium">最大页数</label>
                      <Input type="number" min={1} max={50} value={searchMaxPages} onChange={(e) => setSearchMaxPages(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                      <p className="text-[11px] text-muted-foreground mt-0.5">每次搜索最多翻几页</p>
                    </div>
                    <div>
                      <label className="text-xs font-medium">最大重试</label>
                      <Input type="number" min={1} max={10} value={searchMaxRetries} onChange={(e) => setSearchMaxRetries(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                      <p className="text-[11px] text-muted-foreground mt-0.5">单页失败后重试次数</p>
                    </div>
                    <div>
                      <label className="text-xs font-medium">重试延迟（秒）</label>
                      <Input type="number" min={0.5} max={30} step={0.5} value={searchRetryDelay} onChange={(e) => setSearchRetryDelay(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                      <p className="text-[11px] text-muted-foreground mt-0.5">重试前基础等待</p>
                    </div>
                  </div>
                </div>

                {/* 搜索冷却 */}
                <div className="border-t pt-3">
                  <p className="text-xs font-medium mb-1">搜索冷却</p>
                  <p className="text-[11px] text-muted-foreground mb-2">自适应：连续成功缩短，失败增长</p>
                  <div className="grid grid-cols-3 gap-3">
                    <div>
                      <label className="text-xs font-medium">基准（秒）</label>
                      <Input type="number" min={1} max={60} step={0.5} value={searchCooldownBase} onChange={(e) => setSearchCooldownBase(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                    </div>
                    <div>
                      <label className="text-xs font-medium">最小（秒）</label>
                      <Input type="number" min={1} max={60} step={0.5} value={searchCooldownMin} onChange={(e) => setSearchCooldownMin(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                    </div>
                    <div>
                      <label className="text-xs font-medium">最大（秒）</label>
                      <Input type="number" min={1} max={120} step={0.5} value={searchCooldownMax} onChange={(e) => setSearchCooldownMax(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                    </div>
                  </div>
                </div>

                {/* 回填控制 */}
                <div className="border-t pt-3">
                  <p className="text-xs font-medium mb-1">回填控制</p>
                  <p className="text-[11px] text-muted-foreground mb-2">数据同步面板中回填操作的批次参数</p>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="text-xs font-medium">每批任务数</label>
                      <Input type="number" min={5} max={100} value={backfillSyncBatchSize} onChange={(e) => setBackfillSyncBatchSize(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                    </div>
                    <div>
                      <label className="text-xs font-medium">批次间延迟（秒）</label>
                      <Input type="number" min={1} max={30} step={0.5} value={backfillSyncBatchDelay} onChange={(e) => setBackfillSyncBatchDelay(Number(e.target.value))} className="mt-1 h-8 text-sm" />
                    </div>
                  </div>
                </div>

                <Button
                  size="sm"
                  disabled={crawlSaving}
                  onClick={async () => {
                    if (requestDelayMin > requestDelayMax) {
                      toast.error('最小间隔不能大于最大间隔');
                      return;
                    }
                    setCrawlSaving(true);
                    try {
                      await settingsApi.update({
                        request_delay_min: requestDelayMin,
                        request_delay_max: requestDelayMax,
                        request_batch_limit: requestBatchLimit,
                        request_batch_interval_hours: requestBatchIntervalHours,
                        request_backoff_multiplier: requestBackoffMultiplier,
                        request_backoff_max: requestBackoffMax,
                        crawler_max_concurrent: crawlerMaxConcurrent,
                        search_max_pages: searchMaxPages,
                        search_max_retries: searchMaxRetries,
                        search_retry_delay: searchRetryDelay,
                        search_cooldown_base: searchCooldownBase,
                        search_cooldown_min: searchCooldownMin,
                        search_cooldown_max: searchCooldownMax,
                        search_pool_size: searchPoolSize,
                        search_auto_refresh: searchAutoRefresh,
                        backfill_sync_batch_size: backfillSyncBatchSize,
                        backfill_sync_batch_delay: backfillSyncBatchDelay,
                      });
                      toast.success('爬取配置已保存');
                    } catch (err: any) {
                      toast.error(err.message || '保存失败');
                    } finally {
                      setCrawlSaving(false);
                    }
                  }}
                >
                  <Save className="h-3.5 w-3.5 mr-1" />
                  保存爬取配置
                </Button>
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Start new pipeline (manual) */}
      {!pipelines.some((p) => p.status === 'running' || p.status === 'paused') && !autoConfig.auto_enabled && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">启动数据管道</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-3">
              <select
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
                className="border rounded px-3 py-2 text-sm"
              >
                <option value="monitoring">监控中的博主</option>
                <option value="all">全部博主</option>
                <option value="missing">数据缺失的博主</option>
              </select>
              <Button onClick={startPipeline} disabled={starting}>
                <Play className="h-4 w-4 mr-1" />
                {starting ? '启动中...' : '一键启动'}
              </Button>
            </div>
            <p className="text-xs text-muted-foreground mt-2">
              管道将按5个阶段顺序执行：关键词搜索 → 博主数据 → 作品列表 → 互动数据 → 评论内容
            </p>
          </CardContent>
        </Card>
      )}

      {/* Unified pipeline list with expandable details */}
      {pipelines.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">数据管道</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {pipelines.map((p) => {
              const isExpanded = expandedId === p.id;
              const detail = detailCache[p.id];
              const isActive = p.status === 'running' || p.status === 'paused';

              return (
                <div key={p.id} className={`rounded-lg border ${
                  isActive ? 'border-blue-200' : 'border-gray-100'
                }`}>
                  {/* Pipeline row header */}
                  <div
                    className="flex items-center justify-between p-3 cursor-pointer hover:bg-muted/30 transition-colors"
                    onClick={() => toggleExpand(p.id)}
                  >
                    <div className="flex items-center gap-2">
                      {isExpanded
                        ? <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
                        : <ChevronRight className="h-3.5 w-3.5 text-muted-foreground" />
                      }
                      {getStatusIcon(p.status)}
                      <span className="font-mono text-xs">{p.id.slice(-8)}</span>
                      <span className="text-xs text-muted-foreground">{p.author_count} 博主</span>
                      <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${
                        p.status === 'running' ? 'bg-blue-100 text-blue-700' :
                        p.status === 'paused' ? 'bg-yellow-100 text-yellow-700' :
                        p.status === 'completed' ? 'bg-green-100 text-green-700' :
                        'bg-gray-100 text-gray-500'
                      }`}>
                        {getStatusLabel(p.status)}
                      </span>
                    </div>
                    <div className="flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
                      {isActive && (
                        <>
                          {p.status === 'running' && (
                            <Button size="sm" variant="ghost" className="h-7 px-2" onClick={() => pipelineAction(p.id, 'pause')} disabled={loading}>
                              <Pause className="h-3 w-3" />
                            </Button>
                          )}
                          {p.status === 'paused' && (
                            <Button size="sm" variant="ghost" className="h-7 px-2" onClick={() => pipelineAction(p.id, 'resume')} disabled={loading}>
                              <Play className="h-3 w-3" />
                            </Button>
                          )}
                          <Button size="sm" variant="ghost" className="h-7 px-2" onClick={() => pipelineAction(p.id, 'skip-stage')} disabled={loading}>
                            <SkipForward className="h-3 w-3" />
                          </Button>
                          <Button size="sm" variant="ghost" className="h-7 px-2 text-red-500 hover:text-red-600" onClick={() => pipelineAction(p.id, 'cancel')} disabled={loading}>
                            <X className="h-3 w-3" />
                          </Button>
                        </>
                      )}
                      <button
                        className="h-7 w-7 flex items-center justify-center hover:bg-red-100 rounded text-red-400 hover:text-red-500 transition-colors"
                        title="删除管道及所有任务"
                        onClick={async () => {
                          if (!confirm(`确定删除管道 ${p.id.slice(-8)} 及其所有任务？`)) return;
                          try {
                            await fetch(`/api/pipeline/${p.id}`, { method: 'DELETE' });
                            if (expandedId === p.id) setExpandedId(null);
                            await fetchPipelines();
                          } catch (err) {
                            console.error('Delete pipeline failed:', err);
                          }
                        }}
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>

                  {/* Expanded detail */}
                  {isExpanded && (
                    <div className="px-3 pb-3 border-t border-gray-100">
                      <p className="text-xs text-muted-foreground mt-2">
                        开始于 {new Date(p.started_at).toLocaleString('zh-CN')}
                        {p.completed_at && ` · 结束于 ${new Date(p.completed_at).toLocaleString('zh-CN')}`}
                      </p>
                      {detail ? renderStageDetail(detail) : (
                        <div className="flex items-center gap-2 py-4 justify-center text-xs text-muted-foreground">
                          <RefreshCw className="h-3 w-3 animate-spin" /> 加载中...
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </CardContent>
        </Card>
      )}
    </div>
  );
};
