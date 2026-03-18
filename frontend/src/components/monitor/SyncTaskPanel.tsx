import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { RefreshCw, RotateCcw, Trash2, AlertCircle, CheckCircle2, Clock, ChevronDown, ChevronUp, Users, MessageSquare, StopCircle, Loader2, ExternalLink } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';

interface SyncTask {
  id: number;
  task_type: string;
  source_type: string;
  target_id: number;
  target_name: string;
  status: string;
  error_msg: string;
  triggered_by: string;
  created_at: string;
  updated_at: string;
  finished_at: string | null;
}

interface TasksResponse {
  total: number;
  page: number;
  total_pages: number;
  status_counts: Record<string, number>;
  tasks: SyncTask[];
}

interface QueueCounts {
  pending: number;
  running: number;
  done: number;
  failed: number;
}

interface BackfillStats {
  authors: Record<string, number>;
  comments: Record<string, number>;
  queue: QueueCounts;
  author_queue: QueueCounts;
  comment_queue: QueueCounts;
  author_groups: string[];
}

const TASK_TYPE_LABELS: Record<string, string> = {
  author_info: '作者信息',
  video_list: '作品列表',
  video_detail: '作品互动',
  comments: '评论全量',
};

const STATUS_TABS = [
  { key: 'active', label: '进行中', statuses: ['pending', 'running'] },
  { key: 'done', label: '已同步', statuses: ['done'] },
  { key: 'failed', label: '失败', statuses: ['failed'] },
];

const AUTHOR_STRATEGIES: { key: string; label: string }[] = [
  { key: 'missing_only', label: '仅缺失数据' },
  { key: 'monitoring', label: '所有监控博主' },
  { key: 'monitoring_missing', label: '监控中 + 缺失数据' },
  { key: 'recent_7d', label: '7天内新增' },
  { key: 'recent_30d', label: '30天内新增' },
  { key: 'search_discovered', label: '搜索发现的博主' },
  { key: 'all', label: '全量博主' },
];

const COMMENT_STRATEGIES: { key: string; label: string }[] = [
  { key: 'hot_missing', label: '评论最多·未采集' },
  { key: 'monitoring_hot', label: '监控博主·热门' },
  { key: 'monitoring_recent', label: '监控博主·最新' },
  { key: 'newest_missing', label: '最新发布·未采集' },
  { key: 'all_missing', label: '全量未采集' },
];

const LIMIT_OPTIONS = [
  { value: '100', label: '100' },
  { value: '500', label: '500' },
  { value: '1000', label: '1000' },
  { value: '5000', label: '5000' },
  { value: '', label: '全量' },
];

const COMMENT_MIN_OPTIONS = [
  { value: '0', label: '不限' },
  { value: '50', label: '≥50' },
  { value: '100', label: '≥100' },
  { value: '500', label: '≥500' },
];

function formatTime(iso: string | null) {
  if (!iso) return '-';
  try {
    return new Date(iso).toLocaleString('zh-CN', {
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
  } catch {
    return '-';
  }
}

function TaskTypeBadge({ type }: { type: string }) {
  const colors: Record<string, string> = {
    author_info: 'bg-blue-100 text-blue-700',
    video_list: 'bg-purple-100 text-purple-700',
    video_detail: 'bg-green-100 text-green-700',
    comments: 'bg-orange-100 text-orange-700',
  };
  return (
    <span className={`inline-flex px-2 py-0.5 rounded text-xs font-medium ${colors[type] || 'bg-gray-100 text-gray-700'}`}>
      {TASK_TYPE_LABELS[type] || type}
    </span>
  );
}

function StatusIcon({ status }: { status: string }) {
  if (status === 'done') return <CheckCircle2 className="w-4 h-4 text-green-500" />;
  if (status === 'failed') return <AlertCircle className="w-4 h-4 text-red-500" />;
  if (status === 'running') return <RefreshCw className="w-4 h-4 text-blue-500 animate-spin" />;
  return <Clock className="w-4 h-4 text-gray-400" />;
}

/** Get link path for a task based on its type */
function getTaskLink(task: SyncTask): string | null {
  if (task.task_type === 'author_info' || task.task_type === 'video_list') {
    return `/authors/${task.target_id}`;
  }
  if (task.task_type === 'comments' || task.task_type === 'video_detail') {
    return `/videos/${task.target_id}`;
  }
  return null;
}

// ─── Toggle button: idle → start, busy → cancel ───
function ToggleActionButton({
  busy,
  pending,
  running,
  loading,
  idleLabel,
  onStart,
  onCancel,
}: {
  busy: boolean;
  pending: number;
  running: number;
  loading: boolean;
  idleLabel: string;
  onStart: () => void;
  onCancel: () => void;
}) {
  if (!busy) {
    // Idle state: show start button
    return (
      <Button size="sm" className="w-full" onClick={onStart} disabled={loading}>
        {loading ? <RefreshCw className="w-3.5 h-3.5 mr-1 animate-spin" /> : null}
        {loading ? '入队中…' : `▶ ${idleLabel}`}
      </Button>
    );
  }
  // Busy state: show status + cancel on click
  return (
    <Button
      variant="destructive"
      size="sm"
      className="w-full"
      onClick={onCancel}
      disabled={loading}
    >
      {loading ? (
        <Loader2 className="w-3.5 h-3.5 mr-1 animate-spin" />
      ) : (
        <StopCircle className="w-3.5 h-3.5 mr-1" />
      )}
      {loading
        ? '终止中…'
        : pending > 0
        ? `⏹ 终止 (${pending} 待执行 · ${running} 运行)`
        : `⏹ 终止 (${running} 运行中)`}
    </Button>
  );
}

function BackfillPanel({ stats, onRefresh }: { stats: BackfillStats | null; onRefresh: () => void }) {
  const [collapsed, setCollapsed] = useState(false);
  const [authorStrategy, setAuthorStrategy] = useState('missing_only');
  const [commentStrategy, setCommentStrategy] = useState('hot_missing');
  const [commentLimit, setCommentLimit] = useState('500');
  const [commentMin, setCommentMin] = useState('0');
  const [selectedGroups, setSelectedGroups] = useState<string[]>([]);
  const [authorLoading, setAuthorLoading] = useState(false);
  const [commentLoading, setCommentLoading] = useState(false);

  const authorCount = stats?.authors[authorStrategy] ?? '…';
  const commentCount = stats?.comments[commentStrategy] ?? '…';

  // Independent queue status per task category
  const authorPending = stats?.author_queue?.pending ?? 0;
  const authorRunning = stats?.author_queue?.running ?? 0;
  const authorBusy = authorPending + authorRunning > 0;

  const commentPending = stats?.comment_queue?.pending ?? 0;
  const commentRunning = stats?.comment_queue?.running ?? 0;
  const commentBusy = commentPending + commentRunning > 0;

  const toggleGroup = (g: string) => {
    setSelectedGroups(prev =>
      prev.includes(g) ? prev.filter(x => x !== g) : [...prev, g]
    );
  };

  const startAuthorBackfill = async () => {
    setAuthorLoading(true);
    try {
      const res = await fetch('/api/sync/backfill/authors', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ strategy: authorStrategy, limit: null }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      toast.success(`已入队 ${data.queued} 个博主补全任务${data.skipped ? `（跳过 ${data.skipped} 个）` : ''}`);
      onRefresh();
    } catch (e: any) {
      toast.error(e.message || '博主补全启动失败');
    } finally {
      setAuthorLoading(false);
    }
  };

  const startCommentBackfill = async () => {
    setCommentLoading(true);
    try {
      const res = await fetch('/api/sync/backfill/comments', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          strategy: commentStrategy,
          limit: commentLimit ? parseInt(commentLimit) : null,
          comment_min: parseInt(commentMin),
          author_groups: selectedGroups.length > 0 ? selectedGroups : null,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      toast.success(`已入队 ${data.queued} 个评论采集任务${data.skipped ? `（跳过 ${data.skipped} 个）` : ''}`);
      onRefresh();
    } catch (e: any) {
      toast.error(e.message || '评论采集启动失败');
    } finally {
      setCommentLoading(false);
    }
  };

  const cancelAuthor = async () => {
    setAuthorLoading(true);
    try {
      const res = await fetch('/api/sync/tasks/cancel-pending?task_type=author', { method: 'POST' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      toast.success(`已取消 ${data.cancelled} 个博主待执行任务`);
      onRefresh();
    } catch {
      toast.error('取消失败');
    } finally {
      setAuthorLoading(false);
    }
  };

  const cancelComment = async () => {
    setCommentLoading(true);
    try {
      const res = await fetch('/api/sync/tasks/cancel-pending?task_type=comments', { method: 'POST' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      toast.success(`已取消 ${data.cancelled} 个评论待执行任务`);
      onRefresh();
    } catch {
      toast.error('取消失败');
    } finally {
      setCommentLoading(false);
    }
  };

  return (
    <div className="border rounded-lg overflow-hidden mb-4">
      <button
        onClick={() => setCollapsed(c => !c)}
        className="w-full flex items-center justify-between px-4 py-3 bg-muted/40 hover:bg-muted/60 transition-colors"
      >
        <div className="flex items-center gap-2 text-sm font-medium">
          <RefreshCw className="w-4 h-4" />
          数据回填
          {stats && (
            <div className="flex items-center gap-1 ml-2 text-xs font-normal text-muted-foreground">
              <span className="text-blue-600">■ {stats.queue.pending} 待执行</span>
              <span className="mx-1">·</span>
              <span className="text-green-600">▶ {stats.queue.running} 执行中</span>
              <span className="mx-1">·</span>
              <span className="text-gray-500">✓ {stats.queue.done} 完成</span>
              {stats.queue.failed > 0 && (
                <>
                  <span className="mx-1">·</span>
                  <span className="text-red-500">✗ {stats.queue.failed} 失败</span>
                </>
              )}
            </div>
          )}
        </div>
        {collapsed ? <ChevronDown className="w-4 h-4" /> : <ChevronUp className="w-4 h-4" />}
      </button>

      {!collapsed && (
        <div className="p-4 grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Author backfill */}
          <div className="space-y-3 p-3 border rounded-lg">
            <div className="flex items-center gap-1.5 text-sm font-medium">
              <Users className="w-4 h-4 text-blue-500" />
              博主数据补全
            </div>
            <div className="flex items-center gap-2">
              <label className="text-xs text-muted-foreground whitespace-nowrap">策略</label>
              <select
                value={authorStrategy}
                onChange={e => setAuthorStrategy(e.target.value)}
                className="flex-1 text-sm border rounded px-2 py-1 bg-background"
              >
                {AUTHOR_STRATEGIES.map(s => (
                  <option key={s.key} value={s.key}>
                    {s.label}
                  </option>
                ))}
              </select>
              <span className="text-xs text-muted-foreground whitespace-nowrap">
                → {typeof authorCount === 'number' ? `${authorCount.toLocaleString()} 个` : authorCount}
              </span>
            </div>
            <ToggleActionButton
              busy={authorBusy}
              pending={authorPending}
              running={authorRunning}
              loading={authorLoading}
              idleLabel="开始补全博主"
              onStart={startAuthorBackfill}
              onCancel={cancelAuthor}
            />
          </div>

          {/* Comment backfill */}
          <div className="space-y-3 p-3 border rounded-lg">
            <div className="flex items-center gap-1.5 text-sm font-medium">
              <MessageSquare className="w-4 h-4 text-orange-500" />
              评论批量采集
            </div>
            <div className="flex items-center gap-2">
              <label className="text-xs text-muted-foreground whitespace-nowrap">策略</label>
              <select
                value={commentStrategy}
                onChange={e => setCommentStrategy(e.target.value)}
                className="flex-1 text-sm border rounded px-2 py-1 bg-background"
              >
                {COMMENT_STRATEGIES.map(s => (
                  <option key={s.key} value={s.key}>
                    {s.label}
                  </option>
                ))}
              </select>
              <span className="text-xs text-muted-foreground whitespace-nowrap">
                → {typeof commentCount === 'number' ? `${commentCount.toLocaleString()} 个` : commentCount}
              </span>
            </div>
            <div className="flex items-center gap-2">
              <label className="text-xs text-muted-foreground whitespace-nowrap">数量</label>
              <select
                value={commentLimit}
                onChange={e => setCommentLimit(e.target.value)}
                className="text-sm border rounded px-2 py-1 bg-background"
              >
                {LIMIT_OPTIONS.map(o => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
              <label className="text-xs text-muted-foreground whitespace-nowrap">最低评论数</label>
              <select
                value={commentMin}
                onChange={e => setCommentMin(e.target.value)}
                className="text-sm border rounded px-2 py-1 bg-background"
              >
                {COMMENT_MIN_OPTIONS.map(o => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
            </div>
            {stats && stats.author_groups.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                <span className="text-xs text-muted-foreground self-center">分组</span>
                {stats.author_groups.map(g => (
                  <button
                    key={g}
                    onClick={() => toggleGroup(g)}
                    className={`text-xs px-2 py-0.5 rounded border transition-colors ${
                      selectedGroups.includes(g)
                        ? 'bg-primary text-primary-foreground border-primary'
                        : 'bg-background hover:bg-muted border-input'
                    }`}
                  >
                    {g}
                  </button>
                ))}
              </div>
            )}
            <ToggleActionButton
              busy={commentBusy}
              pending={commentPending}
              running={commentRunning}
              loading={commentLoading}
              idleLabel="开始采集评论"
              onStart={startCommentBackfill}
              onCancel={cancelComment}
            />
          </div>
        </div>
      )}
    </div>
  );
}

export const SyncTaskPanel: React.FC = () => {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState('active');
  const [tasksData, setTasksData] = useState<TasksResponse | null>(null);
  const [backfillStats, setBackfillStats] = useState<BackfillStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());

  const fetchTasks = useCallback(async () => {
    try {
      const tab = STATUS_TABS.find(t => t.key === activeTab);
      const params = tab?.statuses.length === 1
        ? `?status=${tab.statuses[0]}&page_size=100`
        : `?page_size=100`;
      const res = await fetch(`/api/sync/tasks${params}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setTasksData(data);
    } catch (err) {
      console.error('Failed to fetch sync tasks:', err);
    }
  }, [activeTab]);

  const fetchStats = useCallback(async () => {
    try {
      const res = await fetch('/api/sync/backfill/stats');
      if (!res.ok) return;
      setBackfillStats(await res.json());
    } catch {
      // silently ignore
    }
  }, []);

  useEffect(() => {
    fetchTasks();
    fetchStats();
    const interval = setInterval(() => {
      fetchTasks();
      fetchStats();
    }, 5000);
    return () => clearInterval(interval);
  }, [fetchTasks, fetchStats]);

  const retryTask = async (taskId: number) => {
    try {
      const res = await fetch(`/api/sync/tasks/${taskId}/retry`, { method: 'POST' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      toast.success('已重新加入同步队列');
      fetchTasks();
    } catch (err) {
      toast.error('重试失败');
    }
  };

  const retrySelected = async () => {
    for (const id of selectedIds) {
      await retryTask(id);
    }
    setSelectedIds(new Set());
  };

  const clearDone = async () => {
    try {
      const res = await fetch('/api/sync/tasks/clear-done', { method: 'DELETE' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      toast.success(`已清空 ${data.deleted} 条已完成记录`);
      fetchTasks();
      fetchStats();
    } catch (err) {
      toast.error('清空失败');
    }
  };

  const clearFailed = async () => {
    try {
      const res = await fetch('/api/sync/tasks/clear-failed', { method: 'DELETE' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      toast.success(`已删除 ${data.deleted} 条失败记录`);
      setSelectedIds(new Set());
      fetchTasks();
      fetchStats();
    } catch (err) {
      toast.error('删除失败');
    }
  };

  const deleteSelected = async () => {
    if (selectedIds.size === 0) return;
    try {
      const res = await fetch('/api/sync/tasks/batch-delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task_ids: Array.from(selectedIds) }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      toast.success(`已删除 ${data.deleted} 条记录`);
      setSelectedIds(new Set());
      fetchTasks();
      fetchStats();
    } catch (err) {
      toast.error('删除失败');
    }
  };

  const toggleSelect = (id: number) => {
    setSelectedIds(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const toggleSelectAll = () => {
    if (!tasksData) return;
    if (selectedIds.size === tasksData.tasks.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(tasksData.tasks.map(t => t.id)));
    }
  };

  // Get counts for tab badges
  const counts = tasksData?.status_counts || {};
  const activeCount = (counts['pending'] || 0) + (counts['running'] || 0);
  const doneCount = counts['done'] || 0;
  const failedCount = counts['failed'] || 0;

  const tabCounts: Record<string, number> = { active: activeCount, done: doneCount, failed: failedCount };

  const currentTasks = tasksData?.tasks || [];

  return (
    <div className="space-y-4">
      {/* Backfill strategy panel */}
      <BackfillPanel stats={backfillStats} onRefresh={() => { fetchTasks(); fetchStats(); }} />

      {/* Tab header */}
      <div className="flex items-center justify-between">
        <div className="flex gap-1 border rounded-lg p-1 bg-muted/40">
          {STATUS_TABS.map(tab => (
            <button
              key={tab.key}
              onClick={() => { setActiveTab(tab.key); setSelectedIds(new Set()); }}
              className={`px-3 py-1.5 rounded-md text-sm font-medium transition-colors flex items-center gap-1.5 ${
                activeTab === tab.key
                  ? 'bg-white shadow-sm text-foreground'
                  : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              {tab.label}
              <span className={`inline-flex items-center justify-center min-w-[18px] h-[18px] rounded-full text-xs px-1 ${
                tab.key === 'failed' && tabCounts[tab.key] > 0
                  ? 'bg-red-100 text-red-600'
                  : tab.key === 'active' && tabCounts[tab.key] > 0
                  ? 'bg-blue-100 text-blue-600'
                  : 'bg-gray-100 text-gray-600'
              }`}>
                {tabCounts[tab.key] || 0}
              </span>
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          {activeTab === 'done' && (
            <Button variant="outline" size="sm" onClick={clearDone}>
              <Trash2 className="w-3.5 h-3.5 mr-1" />
              清空已完成
            </Button>
          )}
          {activeTab === 'failed' && (
            <>
              {selectedIds.size > 0 && (
                <>
                  <Button variant="outline" size="sm" onClick={retrySelected}>
                    <RotateCcw className="w-3.5 h-3.5 mr-1" />
                    重试选中 ({selectedIds.size})
                  </Button>
                  <Button variant="outline" size="sm" onClick={deleteSelected}>
                    <Trash2 className="w-3.5 h-3.5 mr-1" />
                    删除选中 ({selectedIds.size})
                  </Button>
                </>
              )}
              {failedCount > 0 && (
                <Button variant="destructive" size="sm" onClick={clearFailed}>
                  <Trash2 className="w-3.5 h-3.5 mr-1" />
                  清空全部失败 ({failedCount})
                </Button>
              )}
            </>
          )}
          <Button variant="ghost" size="sm" onClick={fetchTasks} disabled={loading}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          </Button>
        </div>
      </div>

      {/* Task list */}
      {currentTasks.length === 0 ? (
        <div className="text-center py-12 text-muted-foreground text-sm">
          暂无{STATUS_TABS.find(t => t.key === activeTab)?.label}任务
        </div>
      ) : (
        <div className="space-y-2">
          {/* Select-all for failed tab */}
          {activeTab === 'failed' && currentTasks.length > 0 && (
            <div className="flex items-center gap-2 px-3 py-1 text-xs text-muted-foreground">
              <input
                type="checkbox"
                checked={selectedIds.size === currentTasks.length}
                onChange={toggleSelectAll}
                className="rounded"
              />
              全选 ({currentTasks.length})
            </div>
          )}

          {currentTasks.map(task => {
            const link = getTaskLink(task);
            return (
              <div
                key={task.id}
                className={`flex items-center gap-3 p-3 border rounded-lg hover:bg-muted/30 transition-colors ${link ? 'cursor-pointer' : ''}`}
                onClick={() => link && navigate(link)}
              >
                {activeTab === 'failed' && (
                  <input
                    type="checkbox"
                    checked={selectedIds.has(task.id)}
                    onChange={(e) => { e.stopPropagation(); toggleSelect(task.id); }}
                    onClick={(e) => e.stopPropagation()}
                    className="rounded flex-shrink-0"
                  />
                )}

                <StatusIcon status={task.status} />

                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <TaskTypeBadge type={task.task_type} />
                    <span className="text-sm font-medium truncate">
                      {task.target_name || `ID:${task.target_id}`}
                    </span>
                    {link && (
                      <ExternalLink className="w-3 h-3 text-muted-foreground flex-shrink-0" />
                    )}
                  </div>
                  <div className="flex items-center gap-3 mt-1 text-xs text-muted-foreground flex-wrap">
                    <span>
                      {task.status === 'running' ? '执行中...' :
                       task.status === 'pending' ? '等待执行' :
                       task.status === 'done' ? `完成 ${formatTime(task.finished_at)}` :
                       `失败 ${formatTime(task.updated_at)}`}
                    </span>
                    <span>创建 {formatTime(task.created_at)}</span>
                  </div>
                  {task.status === 'failed' && task.error_msg && (
                    <div className="mt-1 text-xs text-red-600 bg-red-50 rounded px-2 py-1 truncate">
                      {task.error_msg}
                    </div>
                  )}
                </div>

                {task.status === 'failed' && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={(e) => { e.stopPropagation(); retryTask(task.id); }}
                    className="flex-shrink-0"
                  >
                    <RotateCcw className="w-3.5 h-3.5 mr-1" />
                    重试
                  </Button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
