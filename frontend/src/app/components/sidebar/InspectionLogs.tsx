import { useEffect, useState } from 'react';
import { Play, Square, CheckCircle2, XCircle, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { api, type InspectLogEntry, type SchedulerStatus } from '../../api';

interface InspectionLogsProps {
  refreshKey?: number;
}

interface SelectedLog {
  entry: InspectLogEntry;
  content: string | null;
}

function formatRelativeTime(isoStr: string) {
  if (!isoStr) return '-';
  const diff = Date.now() - new Date(isoStr).getTime();
  if (diff < 60000) return `${Math.floor(diff / 1000)}秒前`;
  if (diff < 3600000) return `${Math.floor(diff / 60000)}分钟前`;
  if (diff < 86400000) return `${Math.floor(diff / 3600000)}小时前`;
  return new Date(isoStr).toLocaleString('zh-CN', { hour12: false });
}

function formatStartedDisplay(log: InspectLogEntry) {
  if (log.started_at) {
    return new Date(log.started_at).toLocaleString('zh-CN', { hour12: false });
  }

  const fallback = log.name.replace(/\.log$/, '');
  const match = fallback.match(/(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})/);
  if (!match) return fallback;
  return `${match[1]}-${match[2]}-${match[3]} ${match[4]}:${match[5]}:${match[6]}`;
}

function formatDuration(start: string, end: string) {
  if (!start || !end) return '';
  const ms = new Date(end).getTime() - new Date(start).getTime();
  if (Number.isNaN(ms) || ms < 0) return '';
  if (ms < 60000) return `${Math.round(ms / 1000)}s`;
  return `${Math.floor(ms / 60000)}m ${Math.round((ms % 60000) / 1000)}s`;
}

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function InspectionLogs({ refreshKey }: InspectionLogsProps) {
  const [schedulerStatus, setSchedulerStatus] = useState<SchedulerStatus | null>(null);
  const [logs, setLogs] = useState<InspectLogEntry[]>([]);
  const [filter, setFilter] = useState<'all' | 'inspect' | 'reflect'>('all');
  const [selectedLog, setSelectedLog] = useState<SelectedLog | null>(null);
  const [loading, setLoading] = useState(true);
  const [toggling, setToggling] = useState(false);

  const loadData = async () => {
    setLoading(true);
    try {
      const [statusData, logsData] = await Promise.all([
        api.getSchedulerStatus(),
        api.getInspectLogs(),
      ]);
      setSchedulerStatus(statusData);
      setLogs(logsData.entries);
    } catch (error: any) {
      toast.error(error.message || '加载巡检数据失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
    const timer = window.setInterval(() => {
      void loadData();
    }, 30000);

    return () => window.clearInterval(timer);
  }, [refreshKey]);

  const handleToggleScheduler = async () => {
    if (toggling || !schedulerStatus) return;
    setToggling(true);
    try {
      if (schedulerStatus.running) {
        await api.stopScheduler();
        toast.success('调度器已停止');
      } else {
        await api.startScheduler();
        toast.success('调度器已启动');
      }
      await loadData();
    } catch (error: any) {
      toast.error(error.message || '操作失败');
    } finally {
      setToggling(false);
    }
  };

  const handleSelectLog = async (log: InspectLogEntry) => {
    setSelectedLog({ entry: log, content: null });
    try {
      const data = await api.getInspectLogContent(log.file);
      setSelectedLog({ entry: log, content: data.content });
    } catch (error: any) {
      toast.error(error.message || '加载日志内容失败');
      setSelectedLog(null);
    }
  };

  const filteredLogs = filter === 'all' ? logs : logs.filter((log) => log.type === filter);
  const schedulerRunning = schedulerStatus?.running ?? false;

  if (loading) {
    return <div className="p-4 text-sm text-gray-500">加载中...</div>;
  }

  return (
    <div className="flex flex-col h-full">
      <div className="p-4 bg-gradient-to-br from-gray-800/30 via-purple-900/10 to-gray-900/20 border-b border-purple-500/20 shadow-xl shadow-purple-500/10 relative overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-r from-transparent via-purple-500/5 to-transparent pointer-events-none" />
        <div className="absolute top-0 right-0 w-32 h-32 bg-purple-500/5 rounded-full blur-3xl" />
        <div className="flex items-start justify-between mb-3 relative z-10 gap-3">
          <div className="flex-1">
            <div className="text-sm font-medium text-gray-200 mb-1 flex items-center gap-2">
              调度器状态
              {schedulerRunning && (
                <div className="w-1.5 h-1.5 bg-green-400 rounded-full animate-pulse shadow-lg shadow-green-400/50" />
              )}
            </div>
            <div className={`text-xs font-semibold ${schedulerRunning ? 'text-green-400' : 'text-red-400'}`}>
              {schedulerRunning ? `运行中${schedulerStatus?.pid ? ` (PID ${schedulerStatus.pid})` : ''}` : '未运行'}
            </div>
          </div>
          <button
            onClick={() => void handleToggleScheduler()}
            disabled={toggling}
            className={`p-2 rounded transition-all hover:scale-110 border ${
              schedulerRunning
                ? 'bg-red-500/10 text-red-400 hover:bg-red-500/20 border-red-500/30 shadow-sm shadow-red-500/20'
                : 'bg-green-500/10 text-green-400 hover:bg-green-500/20 border-green-500/30 shadow-sm shadow-green-500/20'
            } ${toggling ? 'opacity-50 cursor-not-allowed' : ''}`}
          >
            {toggling ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : schedulerRunning ? <Square className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
          </button>
        </div>

        <div className="text-xs text-gray-400 relative z-10 grid grid-cols-2 gap-2">
          <div className="px-2 py-1 bg-gray-700/30 rounded">巡检间隔: <span className="text-gray-300">{schedulerStatus?.interval_min ?? '-'}分钟</span></div>
          {schedulerStatus?.reflect_mode === 'interval' ? (
            <div className="px-2 py-1 bg-gray-700/30 rounded">自省间隔: <span className="text-gray-300">{schedulerStatus?.reflect_interval_min ?? '-'}分钟</span></div>
          ) : (
            <div className="px-2 py-1 bg-gray-700/30 rounded">自省时间: <span className="text-gray-300">{schedulerStatus?.reflect_time ?? '-'}</span></div>
          )}
          <div className="px-2 py-1 bg-gray-700/30 rounded">上次巡检: <span className="text-gray-300">{formatRelativeTime(schedulerStatus?.last_inspect ?? '')}</span></div>
          <div className="px-2 py-1 bg-gray-700/30 rounded">上次自省: <span className="text-gray-300">{formatRelativeTime(schedulerStatus?.last_reflect ?? '')}</span></div>
        </div>
      </div>

      <div className="p-4 flex gap-3 border-b border-purple-500/20 bg-gradient-to-r from-gray-900/30 to-transparent flex-wrap">
        <button
          onClick={() => setFilter('all')}
          className={`px-3 py-1.5 text-xs rounded transition-all relative overflow-hidden ${
            filter === 'all'
              ? 'bg-gradient-to-r from-purple-500/20 to-pink-500/20 text-purple-300 border border-purple-500/30 shadow-lg shadow-purple-500/10'
              : 'bg-gray-800/50 text-gray-400 hover:bg-gray-800 hover:text-gray-300 border border-transparent'
          }`}
        >
          {filter === 'all' && <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/10 to-transparent animate-[shimmer_2s_infinite] pointer-events-none" />}
          <span className="relative z-10">全部</span>
        </button>
        <button
          onClick={() => setFilter('inspect')}
          className={`px-3 py-1.5 text-xs rounded transition-all relative overflow-hidden ${
            filter === 'inspect'
              ? 'bg-gradient-to-r from-blue-500/20 to-cyan-500/20 text-blue-300 border border-blue-500/30 shadow-lg shadow-blue-500/10'
              : 'bg-gray-800/50 text-gray-400 hover:bg-gray-800 hover:text-gray-300 border border-transparent'
          }`}
        >
          {filter === 'inspect' && <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/10 to-transparent animate-[shimmer_2s_infinite] pointer-events-none" />}
          <span className="relative z-10">巡检</span>
        </button>
        <button
          onClick={() => setFilter('reflect')}
          className={`px-3 py-1.5 text-xs rounded transition-all relative overflow-hidden ${
            filter === 'reflect'
              ? 'bg-gradient-to-r from-purple-500/20 to-indigo-500/20 text-purple-300 border border-purple-500/30 shadow-lg shadow-purple-500/10'
              : 'bg-gray-800/50 text-gray-400 hover:bg-gray-800 hover:text-gray-300 border border-transparent'
          }`}
        >
          {filter === 'reflect' && <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/10 to-transparent animate-[shimmer_2s_infinite] pointer-events-none" />}
          <span className="relative z-10">自省</span>
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-2 relative">
        <div className="absolute top-0 left-0 right-0 h-4 bg-gradient-to-b from-gray-900/50 to-transparent pointer-events-none" />
        {filteredLogs.length === 0 ? (
          <div className="text-sm text-gray-500 text-center py-10">暂无巡检日志</div>
        ) : filteredLogs.map((log) => {
          const isOk = log.exit_code === 0;
          const isError = log.exit_code !== null && log.exit_code !== 0;
          const duration = formatDuration(log.started_at, log.finished_at);
          const typeLabel = log.type === 'inspect' ? '巡检' : '自省';
          return (
            <div
              key={log.file}
              onClick={() => void handleSelectLog(log)}
              className="p-3 bg-gradient-to-br from-gray-800/30 via-gray-800/20 to-gray-900/20 rounded-lg border border-gray-700/50 hover:border-gray-600/50 hover:from-gray-800/50 hover:to-gray-900/30 cursor-pointer transition-all hover:shadow-xl hover:shadow-purple-500/10 relative group overflow-hidden hover:scale-[1.02]"
            >
              <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/0 group-hover:via-white/5 to-transparent transition-all pointer-events-none" />
              {isOk && (
                <div className="absolute top-2 right-2 w-1.5 h-1.5 bg-green-400 rounded-full shadow-lg shadow-green-400/50" />
              )}
              {isError && (
                <div className="absolute top-2 right-2 w-1.5 h-1.5 bg-red-400 rounded-full animate-pulse shadow-lg shadow-red-400/50" />
              )}
              <div className="flex items-start gap-2 relative z-10">
                {isOk ? (
                  <CheckCircle2 className="w-4 h-4 text-green-400 shrink-0 mt-0.5" />
                ) : isError ? (
                  <XCircle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
                ) : (
                  <div className="w-4 h-4 shrink-0 mt-0.5 rounded-full border border-gray-500" />
                )}

                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1.5 flex-wrap">
                    <span className={`text-xs px-2 py-0.5 rounded font-medium ${
                      log.type === 'inspect'
                        ? 'bg-blue-500/20 text-blue-300'
                        : 'bg-purple-500/20 text-purple-300'
                    }`}>
                      {typeLabel}
                    </span>
                    <span className="text-sm font-mono text-gray-300 tabular-nums">{formatStartedDisplay(log)}</span>
                  </div>

                  <div className="flex items-center gap-3 text-xs text-gray-500 flex-wrap">
                    {duration && <span className="tabular-nums">耗时: {duration}</span>}
                    <span className="tabular-nums">大小: {formatSize(log.size_bytes)}</span>
                    <span className={isOk ? 'text-green-400' : isError ? 'text-red-400' : 'text-gray-500'}>
                      {isOk ? 'OK' : isError ? `ERR (${log.exit_code})` : '未记录 exit code'}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {selectedLog && (
        <div
          className="fixed inset-0 bg-black/80 backdrop-blur-sm flex items-center justify-center z-50 p-4 animate-in fade-in duration-150"
          onClick={() => setSelectedLog(null)}
        >
          <div
            className="bg-gradient-to-br from-gray-900 to-gray-950 rounded-xl border border-purple-500/30 max-w-3xl w-full max-h-[80vh] flex flex-col shadow-2xl shadow-purple-500/20 animate-in zoom-in-95 duration-150"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="p-4 border-b border-purple-500/20 bg-gradient-to-r from-gray-800/50 to-gray-900/50 flex items-center justify-between rounded-t-xl gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-3 mb-1">
                  <div className={`w-2 h-2 rounded-full ${
                    selectedLog.entry.exit_code === 0 ? 'bg-green-400 shadow-lg shadow-green-400/50' : 'bg-red-400 shadow-lg shadow-red-400/50'
                  } animate-pulse`} />
                  <h3 className="text-sm font-semibold text-gray-200 truncate">
                    日志详情 - {formatStartedDisplay(selectedLog.entry)}
                  </h3>
                </div>
                <div className="text-xs text-gray-400 truncate">{selectedLog.entry.name}</div>
              </div>
              <button
                onClick={() => setSelectedLog(null)}
                className="text-gray-400 hover:text-gray-200 hover:bg-gray-700/50 p-1.5 rounded transition-all hover:scale-110"
              >
                ✕
              </button>
            </div>

            <div className="p-6 overflow-y-auto flex-1">
              {selectedLog.content === null ? (
                <div className="text-sm text-gray-500 flex items-center gap-2">
                  <Loader2 className="w-4 h-4 animate-spin" />
                  正在加载日志内容...
                </div>
              ) : (
                <pre className="text-xs text-gray-300 font-mono whitespace-pre-wrap bg-black/30 p-4 rounded-lg border border-gray-700/50 leading-relaxed">
                  {selectedLog.content}
                </pre>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
