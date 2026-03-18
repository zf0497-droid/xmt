import React, { useState, useEffect } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { RefreshCw, Activity, Users, Video, Clock, Database, Target, Workflow } from 'lucide-react';
import { SyncTaskPanel } from '@/components/monitor/SyncTaskPanel';
import { IntentionLeadList } from '@/components/intention/IntentionLeadList';
import { PipelinePanel } from '@/components/monitor/PipelinePanel';
import { SystemOverview } from '@/components/monitor/SystemOverview';

interface MonitorStatus {
  monitoring_authors: number;
  total_authors: number;
  total_videos: number;
  running_tasks: number;
  tasks: Array<{
    type: string;
    detail: string;
    elapsed_seconds: number;
  }>;
  timestamp: string;
}

const PAGE_TABS = [
  { key: 'pipeline', label: '数据管道', icon: Workflow },
  { key: 'sync', label: '数据同步', icon: Database },
  { key: 'intention', label: '意向客户', icon: Target },
];

const MonitorDashboard: React.FC = () => {
  const [activePageTab, setActivePageTab] = useState('pipeline');
  const [status, setStatus] = useState<MonitorStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchMonitorStatus = async () => {
    try {
      const response = await fetch('/api/monitoring/status');
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      setStatus(data);
      setError(null);
    } catch (err) {
      console.error('Failed to fetch monitor status:', err);
      setError('获取监控状态失败');
    }
  };

  const fetchAllData = async () => {
    setLoading(true);
    await fetchMonitorStatus();
    setLoading(false);
  };

  useEffect(() => {
    fetchAllData();
    const interval = setInterval(fetchAllData, 30000);
    return () => clearInterval(interval);
  }, []);

  const formatTime = (isoString: string | null) => {
    if (!isoString) return '-';
    try {
      return new Date(isoString).toLocaleString('zh-CN', {
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch {
      return '-';
    }
  };

  if (loading && !status) {
    return (
      <div className="flex items-center justify-center h-screen">
        <RefreshCw className="w-8 h-8 animate-spin" />
        <span className="ml-2">加载中...</span>
      </div>
    );
  }

  return (
    <div className="container mx-auto p-6 space-y-6">
      {/* 页面标题 */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">监控仪表盘</h1>
          <p className="text-muted-foreground">实时监控系统运行状态</p>
        </div>
        <Button onClick={fetchAllData} disabled={loading}>
          <RefreshCw className={`w-4 h-4 mr-2 ${loading ? 'animate-spin' : ''}`} />
          刷新
        </Button>
      </div>

      {/* 错误提示 */}
      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded">
          {error}
        </div>
      )}

      {/* 统计卡片 */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">监控中的博主</CardTitle>
            <Users className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{status?.monitoring_authors || 0}</div>
            <p className="text-xs text-muted-foreground">总共 {status?.total_authors || 0} 个博主</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">视频总数</CardTitle>
            <Video className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{status?.total_videos || 0}</div>
            <p className="text-xs text-muted-foreground">已收录视频</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">运行中的任务</CardTitle>
            <Activity className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{status?.running_tasks || 0}</div>
            <p className="text-xs text-muted-foreground">正在执行</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">最后更新</CardTitle>
            <Clock className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-sm">{status?.timestamp ? formatTime(status.timestamp) : '-'}</div>
            <p className="text-xs text-muted-foreground">系统时间</p>
          </CardContent>
        </Card>
      </div>

      {/* 系统概览 */}
      <SystemOverview />

      {/* 主内容区 Tab 切换 */}
      <Card>
        <CardHeader className="pb-0">
          <div className="flex gap-1 border-b">
            {PAGE_TABS.map(tab => {
              const Icon = tab.icon;
              return (
                <button
                  key={tab.key}
                  onClick={() => setActivePageTab(tab.key)}
                  className={`flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors -mb-px ${
                    activePageTab === tab.key
                      ? 'border-primary text-primary'
                      : 'border-transparent text-muted-foreground hover:text-foreground'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {tab.label}
                </button>
              );
            })}
          </div>
        </CardHeader>

        <CardContent className="pt-4">
          {/* 数据管道 */}
          {activePageTab === 'pipeline' && <PipelinePanel />}

          {/* 数据同步 */}
          {activePageTab === 'sync' && <SyncTaskPanel />}

          {/* 意向客户 */}
          {activePageTab === 'intention' && <IntentionLeadList />}
        </CardContent>
      </Card>
    </div>
  );
};

export default MonitorDashboard;
