import React, { useState, useEffect } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Database, Activity, RefreshCw, CheckCircle2, AlertCircle } from 'lucide-react';

interface SystemStatus {
  tasks: Array<{ type: string; detail: string; elapsed_seconds: number }>;
  database: { status: string; message: string };
  queue: { status: string; pending: number; running: number };
  auto_pipeline: { enabled: boolean; interval_minutes: number; active_pipeline: any };
}

export const SystemOverview: React.FC = () => {
  const [status, setStatus] = useState<SystemStatus | null>(null);

  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const res = await fetch('/api/system/status');
        const data = await res.json();
        setStatus(data);
      } catch (e) {
        console.error('Failed to fetch system status:', e);
      }
    };

    fetchStatus();
    const interval = setInterval(fetchStatus, 10000);
    return () => clearInterval(interval);
  }, []);

  if (!status) return null;

  const StatusBadge = ({ ok }: { ok: boolean }) => (
    ok
      ? <CheckCircle2 className="h-4 w-4 text-green-500" />
      : <AlertCircle className="h-4 w-4 text-red-500" />
  );

  const autoPipeline = status.auto_pipeline;

  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
      {/* Database */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
          <CardTitle className="text-sm font-medium">数据库</CardTitle>
          <Database className="h-4 w-4 text-muted-foreground" />
        </CardHeader>
        <CardContent>
          <div className="flex items-center gap-2">
            <StatusBadge ok={status.database?.status === 'ok'} />
            <span className="text-sm">{status.database?.message || 'Unknown'}</span>
          </div>
        </CardContent>
      </Card>

      {/* Queue */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
          <CardTitle className="text-sm font-medium">任务队列</CardTitle>
          <Activity className="h-4 w-4 text-muted-foreground" />
        </CardHeader>
        <CardContent>
          <div className="flex items-center gap-4">
            <StatusBadge ok={status.queue?.status === 'ok'} />
            <div className="text-sm">
              <span className="font-medium">{status.queue?.pending || 0}</span> 等待
              <span className="mx-1">·</span>
              <span className="font-medium">{status.queue?.running || 0}</span> 执行中
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Auto Pipeline */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
          <CardTitle className="text-sm font-medium">自动更新</CardTitle>
          <RefreshCw className="h-4 w-4 text-muted-foreground" />
        </CardHeader>
        <CardContent>
          <div className="flex items-center gap-2">
            <StatusBadge ok={autoPipeline?.enabled} />
            <span className="text-sm">
              {autoPipeline?.enabled ? '已开启' : '已关闭'}
              {autoPipeline?.enabled && ` · 间隔 ${autoPipeline.interval_minutes} 分钟`}
            </span>
          </div>
          {autoPipeline?.active_pipeline && (
            <p className="text-xs text-muted-foreground mt-1">
              管道运行中: {autoPipeline.active_pipeline.id?.slice(-8)}
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
};
