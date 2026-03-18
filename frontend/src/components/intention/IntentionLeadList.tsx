import React, { useState, useEffect, useCallback } from 'react';
import QRCode from 'react-qr-code';
import { RefreshCw, QrCode, X, ExternalLink } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';

interface IntentionLead {
  comment_id: string;
  user_nickname: string;
  user_sec_uid: string;
  comment_text: string;
  create_time: string | null;
  ip_location: string;
  digg_count: number;
  video_id: number;
  aweme_id: string;
  video_title: string;
  douyin_profile_url: string;
}

interface LeadsResponse {
  total: number;
  keywords_count: number;
  items: IntentionLead[];
}

function formatTime(iso: string | null) {
  if (!iso) return '-';
  try {
    return new Date(iso).toLocaleString('zh-CN', {
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return '-';
  }
}

function QRPopover({ url, nickname }: { url: string; nickname: string }) {
  const [show, setShow] = useState(false);
  return (
    <div className="relative inline-block">
      <button
        onClick={() => setShow(v => !v)}
        className="flex items-center gap-1 text-xs text-primary hover:underline"
        title="查看加好友二维码"
      >
        <QrCode className="w-3.5 h-3.5" />
        二维码
      </button>
      {show && (
        <div className="absolute right-0 top-6 z-50 bg-white border rounded-lg shadow-lg p-3 flex flex-col items-center gap-2 min-w-[160px]">
          <div className="flex items-center justify-between w-full">
            <span className="text-xs font-medium truncate max-w-[110px]">{nickname}</span>
            <button onClick={() => setShow(false)} className="text-muted-foreground hover:text-foreground">
              <X className="w-3 h-3" />
            </button>
          </div>
          <QRCode value={url} size={128} />
          <a
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs text-blue-500 hover:underline flex items-center gap-1"
          >
            <ExternalLink className="w-3 h-3" />
            打开主页
          </a>
        </div>
      )}
    </div>
  );
}

export const IntentionLeadList: React.FC<{ videoId?: number }> = ({ videoId }) => {
  const [data, setData] = useState<LeadsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const PAGE_SIZE = 50;

  const fetchLeads = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        limit: String(PAGE_SIZE),
        offset: String((page - 1) * PAGE_SIZE),
      });
      if (videoId) params.set('video_id', String(videoId));

      const endpoint = videoId
        ? `/api/intention-leads/video/${videoId}?${params}`
        : `/api/intention-leads?${params}`;

      const res = await fetch(endpoint);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      setData(json);
    } catch (err) {
      console.error('Failed to fetch intention leads:', err);
    } finally {
      setLoading(false);
    }
  }, [videoId, page]);

  useEffect(() => {
    fetchLeads();
  }, [fetchLeads]);

  const items = data?.items || [];
  const filtered = search
    ? items.filter(
        l =>
          l.user_nickname.toLowerCase().includes(search.toLowerCase()) ||
          l.comment_text.toLowerCase().includes(search.toLowerCase())
      )
    : items;

  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div className="space-y-3">
      {/* Toolbar */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2">
          {data && (
            <span className="text-sm text-muted-foreground">
              共 <strong>{data.total}</strong> 条意向评论
              {data.keywords_count > 0 && `（命中 ${data.keywords_count} 个关键词）`}
            </span>
          )}
          {data?.total === 0 && data.keywords_count === 0 && (
            <span className="text-sm text-amber-600">
              ⚠ 未配置意向关键词，请先在「意向配置」中添加关键词
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Input
            placeholder="搜索用户/评论"
            value={search}
            onChange={e => setSearch(e.target.value)}
            className="h-7 w-40 text-xs"
          />
          <Button variant="ghost" size="sm" onClick={fetchLeads} disabled={loading} className="h-7">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          </Button>
        </div>
      </div>

      {/* Table */}
      {loading ? (
        <div className="flex items-center justify-center py-12 text-muted-foreground text-sm">
          <RefreshCw className="w-5 h-5 animate-spin mr-2" />
          加载中...
        </div>
      ) : filtered.length === 0 ? (
        <div className="text-center py-12 text-muted-foreground text-sm">
          暂无意向客户数据
        </div>
      ) : (
        <div className="border rounded-lg overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-muted/50">
              <tr className="text-xs text-muted-foreground">
                <th className="text-left p-3 font-medium">用户昵称</th>
                <th className="text-left p-3 font-medium max-w-[200px]">评论内容</th>
                <th className="text-left p-3 font-medium">所属视频</th>
                <th className="text-left p-3 font-medium">评论时间</th>
                <th className="text-left p-3 font-medium">IP属地</th>
                <th className="text-left p-3 font-medium">加好友</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((lead, i) => (
                <tr key={lead.comment_id || i} className="border-t hover:bg-muted/20 transition-colors">
                  <td className="p-3">
                    <span className="font-medium text-sm">{lead.user_nickname || '匿名'}</span>
                  </td>
                  <td className="p-3 max-w-[240px]">
                    <span className="text-xs text-foreground/80 line-clamp-2 break-words">
                      {lead.comment_text}
                    </span>
                  </td>
                  <td className="p-3">
                    <a
                      href={`https://www.douyin.com/video/${lead.aweme_id}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-xs text-blue-500 hover:underline line-clamp-1 max-w-[120px] block"
                      title={lead.video_title}
                    >
                      {lead.video_title || lead.aweme_id}
                    </a>
                  </td>
                  <td className="p-3 whitespace-nowrap text-xs text-muted-foreground">
                    {formatTime(lead.create_time)}
                  </td>
                  <td className="p-3 text-xs text-muted-foreground whitespace-nowrap">
                    {lead.ip_location || '-'}
                  </td>
                  <td className="p-3">
                    <QRPopover url={lead.douyin_profile_url} nickname={lead.user_nickname} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-2 pt-2">
          <Button variant="outline" size="sm" onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1}>
            上一页
          </Button>
          <span className="text-sm text-muted-foreground">第 {page} / {totalPages} 页</span>
          <Button variant="outline" size="sm" onClick={() => setPage(p => Math.min(totalPages, p + 1))} disabled={page === totalPages}>
            下一页
          </Button>
        </div>
      )}
    </div>
  );
};
