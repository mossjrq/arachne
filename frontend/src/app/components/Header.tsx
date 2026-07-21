import { useState, useEffect } from 'react';
import { Play, Square, RefreshCw, MessageSquarePlus, Monitor, Activity } from 'lucide-react';
import { toast } from 'sonner';
import { api, type SchedulerStatus } from '../api';

interface HeaderProps {
  showBrowserView: boolean;
  onToggleBrowserView: () => void;
  onNewConversation: () => void;
  onRefresh?: () => void;
}

export default function Header({ showBrowserView, onToggleBrowserView, onNewConversation, onRefresh }: HeaderProps) {
  const [schedulerRunning, setSchedulerRunning] = useState(false);
  const [schedulerStatus, setSchedulerStatus] = useState<SchedulerStatus | null>(null);
  const [systemStatus, setSystemStatus] = useState<'running' | 'error' | 'idle' | 'none'>('none');
  const [toggling, setToggling] = useState(false);

  const loadSchedulerStatus = async () => {
    try {
      const status = await api.getSchedulerStatus();
      setSchedulerStatus(status);
      setSchedulerRunning(status.running);
      setSystemStatus(status.running ? 'running' : 'idle');
    } catch {
      setSystemStatus('error');
    }
  };

  useEffect(() => {
    loadSchedulerStatus();
    const timer = setInterval(loadSchedulerStatus, 30000);
    return () => clearInterval(timer);
  }, []);

  const handleToggleScheduler = async () => {
    if (toggling) return;
    setToggling(true);
    try {
      if (schedulerRunning) {
        await api.stopScheduler();
        toast.success('调度器已停止');
      } else {
        await api.startScheduler();
        toast.success('调度器已启动');
      }
      await loadSchedulerStatus();
    } catch (e: any) {
      toast.error(e.message || '操作失败');
    } finally {
      setToggling(false);
    }
  };

  const handleRefresh = () => {
    loadSchedulerStatus();
    onRefresh?.();
    toast.success('数据已刷新');
  };

  const formatTimeAgo = (isoStr: string) => {
    if (!isoStr) return '-';
    const diff = Date.now() - new Date(isoStr).getTime();
    if (diff < 60000) return `${Math.floor(diff / 1000)}秒前`;
    if (diff < 3600000) return `${Math.floor(diff / 60000)}分钟前`;
    return `${Math.floor(diff / 3600000)}小时前`;
  };

  return (
    <header className="h-12 bg-gradient-to-r from-[#111111] via-[#1a0a1f] to-[#111111] border-b border-purple-500/20 flex items-center px-3 md:px-6 gap-3 md:gap-6 shrink-0 shadow-lg shadow-purple-500/5">
      {/* Logo */}
      <div className="flex items-center gap-2 relative group">
        <div className="absolute inset-0 bg-purple-500/20 blur-xl rounded-full pointer-events-none group-hover:bg-purple-500/30 transition-all" />
        <div className="relative">
          <Activity className="w-6 h-6 text-purple-400 relative z-10 animate-pulse drop-shadow-[0_0_8px_rgba(168,85,247,0.8)]" />
          <div className="absolute inset-0 w-6 h-6 bg-purple-400/30 rounded-full blur-md animate-ping" />
        </div>
        <h1 className="text-lg font-bold tracking-[0.2em] bg-gradient-to-r from-purple-400 via-pink-400 to-purple-400 bg-clip-text text-transparent relative drop-shadow-[0_0_10px_rgba(168,85,247,0.5)] animate-[glow_3s_ease-in-out_infinite]">
          ARACHNE
        </h1>
      </div>

      {/* Status Indicator */}
      <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-gray-800/50 border border-gray-700/50">
        <div className="relative">
          <div className={`w-2.5 h-2.5 rounded-full ${
            systemStatus === 'running' ? 'bg-green-400 shadow-lg shadow-green-400/50' :
            systemStatus === 'error' ? 'bg-red-400 shadow-lg shadow-red-400/50' :
            systemStatus === 'idle' ? 'bg-gray-400 shadow-lg shadow-gray-400/30' : 'bg-gray-600'
          }`} />
          {systemStatus === 'running' && (
            <>
              <div className="absolute inset-0 w-2.5 h-2.5 rounded-full bg-green-400 animate-ping" />
              <div className="absolute inset-0 w-2.5 h-2.5 rounded-full bg-green-400/50 animate-[glow_2s_ease-in-out_infinite]" />
            </>
          )}
          {systemStatus === 'error' && (
            <div className="absolute inset-0 w-2.5 h-2.5 rounded-full bg-red-400 animate-pulse" />
          )}
        </div>
        <span className={`text-sm font-medium ${
          systemStatus === 'running' ? 'text-green-300' :
          systemStatus === 'error' ? 'text-red-300' :
          systemStatus === 'idle' ? 'text-gray-300' : 'text-gray-500'
        }`}>
          {systemStatus === 'running' ? '运行中' :
           systemStatus === 'error' ? '有异常' :
           systemStatus === 'idle' ? '空闲' : '无任务'}
        </span>
      </div>

      {/* Scheduler Badge */}
      <div
        className={`px-3 py-1 rounded-md text-xs transition-all cursor-help relative overflow-hidden ${
          schedulerRunning
            ? 'bg-gradient-to-r from-green-500/10 to-emerald-500/10 border border-green-500/30 text-gray-300'
            : 'bg-gradient-to-r from-red-500/10 to-orange-500/10 border border-red-500/30 text-gray-300'
        }`}
        title={
          schedulerStatus
            ? (() => {
                const reflectLabel = schedulerStatus.reflect_mode === 'interval'
                  ? `自省间隔: ${schedulerStatus.reflect_interval_min}分钟`
                  : `自省时间: ${schedulerStatus.reflect_time}`;
                return `巡检间隔: ${schedulerStatus.interval_min}分钟\n${reflectLabel}\n上次巡检: ${formatTimeAgo(schedulerStatus.last_inspect)}\n上次自省: ${formatTimeAgo(schedulerStatus.last_reflect)}`;
              })()
            : '调度器未运行'
        }
      >
        {schedulerRunning && (
          <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/5 to-transparent animate-[shimmer_2s_infinite] pointer-events-none" />
        )}
        <div className="relative z-10">
          {schedulerRunning ? (
            <>
              调度器运行中 <span className="text-green-400 font-mono font-semibold tabular-nums">(PID {schedulerStatus?.pid ?? '-'})</span>
            </>
          ) : (
            <span className="text-red-400 font-semibold">调度器未运行</span>
          )}
        </div>
      </div>

      <div className="flex-1" />

      {/* Action Buttons */}
      <div className="flex items-center gap-1.5 md:gap-2">
        <button
          onClick={handleToggleScheduler}
          disabled={toggling}
          className={`p-2 rounded-md transition-all hover:scale-110 relative group ${
            schedulerRunning
              ? 'bg-gradient-to-br from-red-500/20 to-red-600/20 text-red-400 hover:shadow-lg hover:shadow-red-500/20 border border-red-500/30'
              : 'bg-gradient-to-br from-green-500/20 to-green-600/20 text-green-400 hover:shadow-lg hover:shadow-green-500/20 border border-green-500/30'
          } ${toggling ? 'opacity-50 cursor-not-allowed' : ''}`}
          title={schedulerRunning ? '停止调度器' : '启动调度器'}
        >
          <div className="absolute inset-0 bg-white/0 group-hover:bg-white/5 rounded-md transition-colors pointer-events-none" />
          {schedulerRunning ? <Square className="w-4 h-4 relative z-10" /> : <Play className="w-4 h-4 relative z-10" />}
        </button>

        <button
          onClick={handleRefresh}
          className="p-2 rounded-md bg-gradient-to-br from-gray-800 to-gray-900 text-gray-300 hover:text-white hover:scale-110 transition-all border border-gray-700 hover:border-gray-600 hover:shadow-lg hover:shadow-gray-500/10 relative group"
          title="刷新数据"
        >
          <div className="absolute inset-0 bg-white/0 group-hover:bg-white/5 rounded-md transition-colors pointer-events-none" />
          <RefreshCw className="w-4 h-4 relative z-10 group-hover:rotate-180 transition-transform duration-500" />
        </button>

        <button
          onClick={onNewConversation}
          className="p-2 rounded-md bg-gradient-to-br from-blue-500/20 to-cyan-500/20 text-blue-400 hover:text-blue-300 hover:scale-110 transition-all border border-blue-500/30 hover:shadow-lg hover:shadow-blue-500/20 relative group"
          title="新对话"
        >
          <div className="absolute inset-0 bg-white/0 group-hover:bg-white/5 rounded-md transition-colors pointer-events-none" />
          <MessageSquarePlus className="w-4 h-4 relative z-10" />
        </button>

        <button
          onClick={onToggleBrowserView}
          className={`p-2 rounded-md transition-all hover:scale-110 relative group ${
            showBrowserView
              ? 'bg-gradient-to-br from-purple-500/30 to-pink-500/30 text-purple-300 shadow-lg shadow-purple-500/20 border border-purple-500/50'
              : 'bg-gradient-to-br from-gray-800 to-gray-900 text-gray-300 hover:text-white border border-gray-700 hover:border-gray-600 hover:shadow-lg hover:shadow-gray-500/10'
          }`}
          title="浏览器视图"
        >
          <div className="absolute inset-0 bg-white/0 group-hover:bg-white/5 rounded-md transition-colors pointer-events-none" />
          <Monitor className="w-4 h-4 relative z-10" />
        </button>
      </div>
    </header>
  );
}
