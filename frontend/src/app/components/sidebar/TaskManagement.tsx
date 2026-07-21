import { useEffect, useState } from 'react';
import { ChevronDown, ChevronRight, Pause, Play, Download, X, FileText, Eye, Loader2, Bug, Zap } from 'lucide-react';
import { toast } from 'sonner';
import { api, type LegacyTask, type Mission, type SubTask as ApiSubTask } from '../../api';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '../ui/tabs';

interface TaskManagementProps {
  refreshKey?: number;
}

interface OutputFile {
  path: string;
  name: string;
}

interface CsvPreview {
  fileName: string;
  path: string;
  columns: string[];
  rows: Record<string, string>[];
  totalRows: number;
}

interface MissionPreview {
  title: string;
  subtitle: string;
  files: OutputFile[];
}

function asArray<T>(value: T[] | undefined | null) {
  return Array.isArray(value) ? value : [];
}

function asRecord(value: Record<string, any> | undefined | null) {
  return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
}

function normalizeBee(bee: any) {
  return {
    ...bee,
    health_issues: asArray(bee?.health_issues),
  };
}

function normalizeSubTask(subTask: any): ApiSubTask {
  return {
    ...subTask,
    progress: asRecord(subTask?.progress),
    subtasks: asArray(subTask?.subtasks),
    bees: asArray(subTask?.bees).map(normalizeBee),
    description: subTask?.description || '',
    output_file: subTask?.output_file || '',
  };
}

function normalizeMission(mission: any): Mission {
  return {
    ...mission,
    type: mission?.type === 'automation' ? 'automation' : 'crawler',
    subtasks: asArray(mission?.subtasks).map(normalizeSubTask),
    phases: asArray(mission?.phases),
    description: mission?.description || '',
    user_request: mission?.user_request || '',
  };
}

function normalizeLegacyTask(task: any): LegacyTask {
  return {
    ...task,
    progress: asRecord(task?.progress),
    subtasks: asArray(task?.subtasks),
    bee: task?.bee ? normalizeBee(task.bee) : null,
    description: task?.description || '',
  };
}

function collectOutputFiles(items: any[] = []) {
  const files = new Map<string, OutputFile>();

  const visit = (entries: any[]) => {
    for (const entry of entries) {
      const outputPath = typeof entry?.output_file === 'string' ? entry.output_file : '';
      if (outputPath && !files.has(outputPath)) {
        files.set(outputPath, {
          path: outputPath,
          name: outputPath.split('/').pop() || outputPath,
        });
      }
      if (Array.isArray(entry?.subtasks) && entry.subtasks.length > 0) {
        visit(entry.subtasks);
      }
    }
  };

  visit(items);
  return Array.from(files.values());
}

function getMissionStats(mission: Mission) {
  let completedSubTasks = 0;
  let totalSubTasks = 0;
  let rowsCollected = 0;

  for (const subTask of mission.subtasks) {
    const progress = subTask.progress || {};
    completedSubTasks += Number(progress.completed || 0);
    totalSubTasks += Number(progress.total || 0);
    rowsCollected += Number(progress.rows_total || 0);
  }

  const totalWorkers = mission.subtasks.reduce((sum, subTask) => sum + subTask.bees.length, 0);
  const activeWorkers = mission.subtasks.reduce((sum, subTask) => (
    sum + subTask.bees.filter((bee) => bee.status === 'running').length
  ), 0);
  const progress = totalSubTasks > 0 ? Math.round((completedSubTasks / totalSubTasks) * 100) : (mission.status === 'completed' ? 100 : 0);
  const files = collectOutputFiles(mission.subtasks);

  return {
    progress,
    totalSubTasks,
    completedSubTasks,
    rowsCollected,
    totalWorkers,
    activeWorkers,
    files,
  };
}

function getLegacyTaskStats(task: LegacyTask) {
  const progressInfo = task.progress || {};
  const completedSubTasks = Number(progressInfo.completed || 0);
  const totalSubTasks = Number(progressInfo.total || 0);
  const rowsCollected = Number(progressInfo.rows_total || 0);
  const progress = totalSubTasks > 0 ? Math.round((completedSubTasks / totalSubTasks) * 100) : (task.status === 'completed' ? 100 : 0);

  return {
    progress,
    completedSubTasks,
    totalSubTasks,
    rowsCollected,
    files: collectOutputFiles(task.subtasks),
  };
}

function downloadFile(path: string) {
  const link = document.createElement('a');
  link.href = api.downloadCsv(path);
  link.rel = 'noopener noreferrer';
  document.body.appendChild(link);
  link.click();
  link.remove();
}

export default function TaskManagement({ refreshKey }: TaskManagementProps) {
  const [missions, setMissions] = useState<Mission[]>([]);
  const [legacyTasks, setLegacyTasks] = useState<LegacyTask[]>([]);
  const [holdMap, setHoldMap] = useState<Record<string, string>>({});
  const [expandedMissions, setExpandedMissions] = useState<Set<string>>(new Set());
  const [csvPreview, setCsvPreview] = useState<CsvPreview | null>(null);
  const [missionPreview, setMissionPreview] = useState<MissionPreview | null>(null);
  const [loading, setLoading] = useState(true);
  const [togglingPlatform, setTogglingPlatform] = useState<string | null>(null);
  const [previewingPath, setPreviewingPath] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    try {
      const [tasksData, holdData] = await Promise.all([
        api.getTasks(),
        api.getHoldStatus(),
      ]);
      setMissions(asArray(tasksData.missions).map(normalizeMission));
      setLegacyTasks(asArray(tasksData.tasks).map(normalizeLegacyTask));
      setHoldMap(asRecord(holdData.holds) as Record<string, string>);
    } catch (error: any) {
      toast.error(error.message || '加载任务失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [refreshKey]);

  const toggleExpanded = (id: string) => {
    setExpandedMissions((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const getHoldState = (platform: string) => {
    const platformKey = `tasks/${platform}/HOLD`;
    const globalKey = 'tasks/HOLD';
    const reason = holdMap[platformKey] || holdMap[globalKey] || '';
    return {
      isHeld: Boolean(reason),
      reason,
    };
  };

  const handlePauseResume = async (platform: string, isHeld: boolean) => {
    const action = isHeld ? '恢复' : '暂停';
    const message = isHeld
      ? `确定要恢复 ${platform} 的工蜂吗？`
      : `确定要暂停 ${platform} 的所有工蜂吗？`;

    if (!window.confirm(message)) return;

    setTogglingPlatform(platform);
    try {
      if (isHeld) {
        await api.deleteHold(platform);
      } else {
        await api.createHold(platform, 'user: paused from dashboard');
      }
      toast.success(`任务已${action}`);
      await loadData();
    } catch (error: any) {
      toast.error(error.message || `${action}失败`);
    } finally {
      setTogglingPlatform(null);
    }
  };

  const handlePreviewCSV = async (file: OutputFile) => {
    setPreviewingPath(file.path);
    try {
      const preview = await api.previewCsv(file.path, 50);
      setCsvPreview({
        fileName: file.name,
        path: file.path,
        columns: preview.columns,
        rows: preview.rows,
        totalRows: preview.total_rows,
      });
    } catch (error: any) {
      toast.error(error.message || '加载 CSV 预览失败');
    } finally {
      setPreviewingPath(null);
    }
  };

  const handleOpenMissionPreview = (title: string, subtitle: string, files: OutputFile[]) => {
    if (!files.length) {
      toast.error('暂无可预览的输出文件');
      return;
    }
    setMissionPreview({ title, subtitle, files });
  };

  const handleDownloadFiles = (files: OutputFile[]) => {
    if (!files.length) {
      toast.error('暂无可下载的 CSV 文件');
      return;
    }

    files.forEach((file, index) => {
      window.setTimeout(() => downloadFile(file.path), index * 150);
    });
    toast.success(`开始下载 ${files.length} 个文件`);
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'running': return 'bg-blue-500';
      case 'completed': return 'bg-green-500';
      case 'failed': return 'bg-red-500';
      case 'paused': return 'bg-orange-500';
      case 'pending': return 'bg-gray-500';
      case 'dead': return 'bg-gray-700';
      default: return 'bg-gray-600';
    }
  };

  const getStatusLabel = (status: string) => {
    const labels: Record<string, string> = {
      running: '运行中',
      completed: '已完成',
      failed: '失败',
      paused: '已暂停',
      pending: '待处理',
      dead: '已停止',
    };
    return labels[status] || status;
  };

  function renderMissionCard(mission: Mission) {
    const stats = getMissionStats(mission);
    const isExpanded = expandedMissions.has(mission.mission_id);
    const holdState = getHoldState(mission.platform);
    const isBusy = togglingPlatform === mission.platform;

    return (
      <div
        key={mission.mission_id}
        className="bg-gradient-to-br from-gray-800/30 via-gray-800/20 to-gray-900/30 rounded-lg border border-gray-700/50 overflow-hidden hover:border-gray-600/50 transition-all hover:shadow-xl hover:shadow-purple-500/10 relative group hover:scale-[1.01]"
      >
        {mission.status === 'running' && !holdState.isHeld && (
          <>
            <div className="absolute inset-0 bg-gradient-to-r from-transparent via-blue-500/5 to-transparent animate-[shimmer_3s_infinite] pointer-events-none" />
            <div className="absolute top-2 right-2 w-2 h-2 bg-blue-400 rounded-full animate-pulse shadow-lg shadow-blue-400/50" />
          </>
        )}
        {holdState.isHeld && (
          <div className="absolute top-2 right-2 w-2 h-2 bg-orange-400 rounded-full animate-pulse shadow-lg shadow-orange-400/50" />
        )}
        {mission.status === 'completed' && !holdState.isHeld && (
          <div className="absolute top-2 right-2 w-2 h-2 bg-green-400 rounded-full shadow-lg shadow-green-400/50" />
        )}

        <div className="relative pl-3 z-10">
          <div className={`absolute left-0 top-0 bottom-0 w-1 ${holdState.isHeld ? 'bg-orange-500' : getStatusColor(mission.status)} ${mission.status === 'running' && !holdState.isHeld ? 'animate-pulse' : ''}`} />

          <div className="p-3">
            <div className="flex items-start justify-between mb-2 gap-3">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-1 flex-wrap">
                  <span className="text-base font-mono font-semibold text-purple-400 truncate">{mission.mission_id}</span>
                  <span className="text-xs px-2 py-0.5 bg-gray-700 rounded text-gray-300 shrink-0 font-medium">
                    {mission.platform}
                  </span>
                  <span className={`text-xs px-2 py-0.5 rounded font-medium ${
                    holdState.isHeld ? 'bg-orange-500/20 text-orange-300' :
                    mission.status === 'running' ? 'bg-blue-500/20 text-blue-300' :
                    mission.status === 'completed' ? 'bg-green-500/20 text-green-300' :
                    mission.status === 'failed' ? 'bg-red-500/20 text-red-300' :
                    mission.status === 'paused' ? 'bg-orange-500/20 text-orange-300' :
                    'bg-gray-500/20 text-gray-300'
                  }`}>
                    {holdState.isHeld ? '已暂停' : getStatusLabel(mission.status)}
                  </span>
                </div>
                <div className="text-sm text-gray-300 line-clamp-2 leading-relaxed">{mission.description || mission.user_request || '暂无描述'}</div>
                {holdState.reason && (
                  <div className="text-xs text-orange-300/80 mt-1 truncate" title={holdState.reason}>
                    暂停原因: {holdState.reason}
                  </div>
                )}
              </div>

              <div className="flex items-center gap-1 relative shrink-0">
                <button
                  onClick={() => handleOpenMissionPreview(mission.mission_id, mission.platform, stats.files)}
                  className="p-1.5 rounded transition-all hover:scale-110 border bg-gradient-to-br from-blue-500/10 to-cyan-500/10 text-blue-400 hover:from-blue-500/20 hover:to-cyan-500/20 border-blue-500/30 shadow-md shadow-blue-500/20 hover:shadow-blue-500/40 relative group/btn"
                  title="预览任务数据"
                >
                  <div className="absolute inset-0 bg-white/0 group-hover/btn:bg-white/5 rounded transition-colors" />
                  <Eye className="w-3.5 h-3.5 relative" />
                </button>

                <button
                  onClick={() => handleDownloadFiles(stats.files)}
                  className="p-1.5 rounded transition-all hover:scale-110 border bg-gradient-to-br from-green-500/10 to-emerald-500/10 text-green-400 hover:from-green-500/20 hover:to-emerald-500/20 border-green-500/30 shadow-md shadow-green-500/20 hover:shadow-green-500/40 relative group/btn"
                  title="下载任务数据"
                >
                  <div className="absolute inset-0 bg-white/0 group-hover/btn:bg-white/5 rounded transition-colors" />
                  <Download className="w-3.5 h-3.5 relative" />
                </button>

                <button
                  onClick={() => void handlePauseResume(mission.platform, holdState.isHeld)}
                  disabled={isBusy}
                  className={`p-1.5 rounded transition-all hover:scale-110 border shadow-md hover:shadow-lg relative group/btn ${
                    holdState.isHeld
                      ? 'bg-gradient-to-br from-blue-500/10 to-cyan-500/10 text-blue-400 hover:from-blue-500/20 hover:to-cyan-500/20 border-blue-500/30 shadow-blue-500/20 hover:shadow-blue-500/40'
                      : 'bg-gradient-to-br from-orange-500/10 to-amber-500/10 text-orange-400 hover:from-orange-500/20 hover:to-amber-500/20 border-orange-500/30 shadow-orange-500/20 hover:shadow-orange-500/40'
                  } ${isBusy ? 'opacity-60 cursor-not-allowed' : ''}`}
                  title={holdState.isHeld ? '恢复任务' : '暂停任务'}
                >
                  <div className="absolute inset-0 bg-white/0 group-hover/btn:bg-white/5 rounded transition-colors" />
                  {isBusy ? <Loader2 className="w-3.5 h-3.5 relative animate-spin" /> : holdState.isHeld ? <Play className="w-3.5 h-3.5 relative" /> : <Pause className="w-3.5 h-3.5 relative" />}
                </button>

                {mission.subtasks.length > 0 && (
                  <button
                    onClick={() => toggleExpanded(mission.mission_id)}
                    className="p-1.5 text-gray-400 hover:text-gray-200 hover:bg-gray-700/50 rounded transition-all hover:scale-110 relative group/btn"
                  >
                    <div className="absolute inset-0 bg-white/0 group-hover/btn:bg-white/5 rounded transition-colors" />
                    {isExpanded ? <ChevronDown className="w-4 h-4 transition-transform relative" /> : <ChevronRight className="w-4 h-4 transition-transform relative" />}
                  </button>
                )}
              </div>
            </div>

            <div className="mb-2">
              <div className="flex items-center justify-between text-xs text-gray-400 mb-1">
                <span>进度: {stats.completedSubTasks}/{stats.totalSubTasks}</span>
                <span className="font-semibold">{stats.progress}%</span>
              </div>
              <div className="h-1.5 bg-gray-700 rounded-full overflow-hidden relative">
                <div
                  className={`h-full transition-all relative ${
                    mission.status === 'completed'
                      ? 'bg-gradient-to-r from-green-500 to-emerald-400'
                      : holdState.isHeld
                      ? 'bg-gradient-to-r from-orange-500 to-amber-400'
                      : 'bg-gradient-to-r from-blue-500 to-cyan-400'
                  }`}
                  style={{ width: `${stats.progress}%` }}
                >
                  {mission.status === 'running' && !holdState.isHeld && (
                    <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/30 to-transparent animate-[shimmer_2s_infinite] pointer-events-none" />
                  )}
                </div>
              </div>
            </div>

            <div className="flex items-center gap-2 md:gap-3 text-xs flex-wrap">
              <div className="flex items-center gap-1.5 px-2 py-1 bg-gradient-to-r from-green-500/10 to-emerald-500/10 rounded border border-green-500/20 shadow-sm hover:shadow-green-500/20 transition-all">
                <span className="text-gray-400">已采集:</span>
                <span className="text-green-400 font-semibold tabular-nums">{stats.rowsCollected.toLocaleString()}</span>
                <span className="text-gray-500">行</span>
              </div>
              <div className="flex items-center gap-1.5 px-2 py-1 bg-gradient-to-r from-blue-500/10 to-cyan-500/10 rounded border border-blue-500/20 shadow-sm hover:shadow-blue-500/20 transition-all">
                <span className="text-gray-400">工蜂:</span>
                <span className="text-blue-400 font-semibold tabular-nums">{stats.activeWorkers}</span>
                <span className="text-gray-500">/{stats.totalWorkers}</span>
              </div>
              <div className="flex items-center gap-1.5 px-2 py-1 bg-gradient-to-r from-purple-500/10 to-pink-500/10 rounded border border-purple-500/20 shadow-sm hover:shadow-purple-500/20 transition-all">
                <span className="text-gray-400">输出:</span>
                <span className="text-purple-300 font-semibold tabular-nums">{stats.files.length}</span>
                <span className="text-gray-500">个文件</span>
              </div>
            </div>
          </div>
        </div>

        {isExpanded && mission.subtasks.length > 0 && (
          <div className="border-t border-gray-700/50 bg-gray-900/30 p-3 space-y-3">
            {mission.subtasks.map((subTask: ApiSubTask) => {
              const outputFiles = collectOutputFiles([subTask]);
              return (
                <div key={subTask.subtask_id} className="space-y-2">
                  <div className="text-xs text-gray-400">
                    <span className="font-mono font-semibold text-purple-300">{subTask.subtask_id}</span>
                    {' - '}
                    {subTask.description || '暂无描述'}
                  </div>

                  <div className="pl-4 space-y-1">
                    {subTask.bees.length === 0 ? (
                      <div className="text-xs text-gray-600">暂无关联工蜂</div>
                    ) : subTask.bees.map((worker) => (
                      <div key={worker.bee_id} className="text-xs flex items-center gap-2 text-gray-500 flex-wrap">
                        <span className="font-mono font-semibold text-blue-300 shrink-0">{worker.bee_id}</span>
                        {worker.pid && <span className="shrink-0 font-mono tabular-nums">PID: {worker.pid}</span>}
                        <span className="shrink-0 tabular-nums">重启: {worker.restart_count}次</span>
                        <span className={`${worker.health_issues.length ? 'text-yellow-400' : 'text-green-400'} shrink-0 font-medium`}>
                          {worker.health_issues.length ? worker.health_issues.join(', ') : 'healthy'}
                        </span>
                        {worker.started_at && <span className="shrink-0 font-mono tabular-nums">启动: {worker.started_at.slice(0, 16).replace('T', ' ')}</span>}
                      </div>
                    ))}
                  </div>

                  {outputFiles.length > 0 && (
                    <div className="pl-4 space-y-1">
                      {outputFiles.map((file) => (
                        <div key={file.path} className="text-xs flex items-center gap-2 group/file">
                          <FileText className="w-3 h-3 text-gray-500 shrink-0" />
                          <span className="text-gray-400 group-hover/file:text-gray-300 transition-colors font-mono truncate flex-1 min-w-0" title={file.path}>{file.name}</span>
                          <button
                            onClick={() => void handlePreviewCSV(file)}
                            className="p-1 text-blue-400 hover:text-blue-300 hover:bg-blue-500/10 rounded transition-all hover:scale-110 border border-transparent hover:border-blue-500/30 opacity-0 group-hover/file:opacity-100"
                            title="预览"
                          >
                            {previewingPath === file.path ? <Loader2 className="w-3 h-3 animate-spin" /> : <span className="text-[10px]">预览</span>}
                          </button>
                          <button
                            onClick={() => downloadFile(file.path)}
                            className="p-1 text-green-400 hover:text-green-300 hover:bg-green-500/10 rounded transition-all hover:scale-110 border border-transparent hover:border-green-500/30 opacity-0 group-hover/file:opacity-100"
                            title="下载"
                          >
                            <span className="text-[10px]">下载</span>
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    );
  }

  function renderLegacyTask(task: LegacyTask) {
    const stats = getLegacyTaskStats(task);
    return (
      <div key={task.task_id} className="p-3 bg-gray-800/20 rounded border border-gray-700/30 text-xs text-gray-500 hover:bg-gray-800/30 transition-all group">
        <div className="flex items-start justify-between gap-3 mb-2">
          <div className="min-w-0">
            <div className="flex items-center gap-2 mb-1 flex-wrap">
              <span className="font-mono font-semibold text-purple-300">{task.task_id}</span>
              <span className="px-2 py-0.5 bg-gray-700/50 rounded font-medium">{task.platform}</span>
              <span className={`px-2 py-0.5 rounded font-medium ${
                task.status === 'completed' ? 'bg-green-500/20 text-green-300' :
                task.status === 'failed' || task.status === 'dead' ? 'bg-red-500/20 text-red-300' :
                'bg-gray-500/20 text-gray-300'
              }`}>
                {getStatusLabel(task.status)}
              </span>
            </div>
            <div className="text-[11px] text-gray-400">{task.description || '暂无描述'}</div>
          </div>
          <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity shrink-0">
            <button
              onClick={() => handleOpenMissionPreview(task.task_id, task.platform, stats.files)}
              className="p-1 rounded transition-all hover:scale-110 border bg-blue-500/10 text-blue-400 hover:bg-blue-500/20 border-blue-500/30"
              title="预览"
            >
              <Eye className="w-3 h-3" />
            </button>
            <button
              onClick={() => handleDownloadFiles(stats.files)}
              className="p-1 rounded transition-all hover:scale-110 border bg-green-500/10 text-green-400 hover:bg-green-500/20 border-green-500/30"
              title="下载"
            >
              <Download className="w-3 h-3" />
            </button>
          </div>
        </div>
        <div className="mb-2">
          <div className="flex items-center justify-between text-[11px] text-gray-400 mb-1">
            <span>进度: {stats.completedSubTasks}/{stats.totalSubTasks}</span>
            <span>{stats.progress}%</span>
          </div>
          <div className="h-1.5 bg-gray-700 rounded-full overflow-hidden">
            <div className="h-full bg-gradient-to-r from-blue-500 to-cyan-400" style={{ width: `${stats.progress}%` }} />
          </div>
        </div>
        <div className="flex items-center gap-3 flex-wrap text-[11px]">
          <span>输出文件: {stats.files.length}</span>
          {stats.rowsCollected > 0 && <span>已采集: {stats.rowsCollected.toLocaleString()} 行</span>}
          {task.bee && (
            <span className={task.bee.status === 'running' ? 'text-blue-300' : 'text-gray-400'}>
              工蜂状态: {task.bee.status || 'unknown'}
            </span>
          )}
        </div>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-4 text-sm text-gray-500 flex items-center gap-2">
        <Loader2 className="w-4 h-4 animate-spin" />
        正在加载任务...
      </div>
    );
  }

  return (
    <div className="p-4 space-y-3">
      <Tabs defaultValue="crawler" className="w-full">
        <TabsList className="w-full bg-gray-800/50 border border-gray-700/50 rounded-lg p-1">
          <TabsTrigger
            value="crawler"
            className="flex-1 data-[state=active]:bg-purple-500/20 data-[state=active]:text-purple-300 data-[state=active]:border-purple-500/30 rounded-md text-gray-400 gap-1.5 text-xs"
          >
            <Bug className="w-3.5 h-3.5" />
            爬虫任务
            {missions.filter(m => m.type === 'crawler').length > 0 && (
              <span className="ml-1 px-1.5 py-0.5 bg-purple-500/20 rounded-full text-[10px] font-semibold text-purple-300">
                {missions.filter(m => m.type === 'crawler').length}
              </span>
            )}
          </TabsTrigger>
          <TabsTrigger
            value="automation"
            className="flex-1 data-[state=active]:bg-cyan-500/20 data-[state=active]:text-cyan-300 data-[state=active]:border-cyan-500/30 rounded-md text-gray-400 gap-1.5 text-xs"
          >
            <Zap className="w-3.5 h-3.5" />
            自动化任务
            {missions.filter(m => m.type === 'automation').length > 0 && (
              <span className="ml-1 px-1.5 py-0.5 bg-cyan-500/20 rounded-full text-[10px] font-semibold text-cyan-300">
                {missions.filter(m => m.type === 'automation').length}
              </span>
            )}
          </TabsTrigger>
        </TabsList>

        <TabsContent value="crawler">
          <div className="space-y-3 mt-3">
            {missions.filter(m => m.type === 'crawler').length === 0 && (
              <div className="p-4 rounded-lg border border-gray-700/40 bg-gray-900/20 text-sm text-gray-500 text-center">
                暂无爬虫任务
              </div>
            )}
            {missions.filter(m => m.type === 'crawler').map(mission => renderMissionCard(mission))}
            {legacyTasks.length > 0 && (
              <div className="mt-4 pt-4 border-t border-gray-800">
                <div className="flex items-center gap-2 mb-3">
                  <div className="w-1 h-4 bg-gradient-to-b from-gray-600 to-gray-700 rounded-full opacity-60" />
                  <h3 className="text-sm font-semibold text-gray-400 opacity-60">历史任务</h3>
                  <div className="flex-1 h-px bg-gradient-to-r from-gray-800 to-transparent" />
                </div>
                <div className="space-y-2">
                  {legacyTasks.map(task => renderLegacyTask(task))}
                </div>
              </div>
            )}
          </div>
        </TabsContent>

        <TabsContent value="automation">
          <div className="space-y-3 mt-3">
            {missions.filter(m => m.type === 'automation').length === 0 && (
              <div className="p-4 rounded-lg border border-gray-700/40 bg-gray-900/20 text-sm text-gray-500 text-center">
                暂无自动化任务
              </div>
            )}
            {missions.filter(m => m.type === 'automation').map(mission => renderMissionCard(mission))}
          </div>
        </TabsContent>
      </Tabs>

      {missionPreview && (
        <div
          className="fixed inset-0 bg-black/80 backdrop-blur-sm flex items-center justify-center z-50 p-4 animate-in fade-in duration-150"
          onClick={() => setMissionPreview(null)}
        >
          <div
            className="bg-gradient-to-br from-gray-900 to-gray-950 rounded-xl border border-purple-500/30 max-w-3xl w-full max-h-[80vh] flex flex-col shadow-2xl shadow-purple-500/20 animate-in zoom-in-95 duration-150"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="p-4 border-b border-purple-500/20 bg-gradient-to-r from-gray-800/50 to-gray-900/50 flex items-center justify-between rounded-t-xl shrink-0">
              <div>
                <div className="flex items-center gap-3 mb-1">
                  <div className="w-2 h-2 bg-blue-400 rounded-full animate-pulse shadow-lg shadow-blue-400/50" />
                  <h3 className="text-sm font-semibold text-gray-200">任务数据预览</h3>
                </div>
                <div className="text-xs text-gray-400">
                  <span className="font-mono font-semibold text-purple-300">{missionPreview.title}</span>
                  <span className="mx-2">·</span>
                  <span className="font-medium">{missionPreview.subtitle}</span>
                </div>
              </div>
              <button
                onClick={() => setMissionPreview(null)}
                className="text-gray-400 hover:text-gray-200 hover:bg-gray-700/50 p-1.5 rounded transition-all hover:scale-110"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-4">
              <div className="space-y-2">
                <div className="text-xs text-gray-400 mb-3">
                  共 <span className="text-green-400 font-semibold">{missionPreview.files.length}</span> 个输出文件
                </div>
                {missionPreview.files.map((file) => (
                  <div
                    key={file.path}
                    className="p-3 bg-gray-800/30 rounded-lg border border-gray-700/50 hover:border-gray-600/50 transition-all group"
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="flex items-center gap-2 flex-1 min-w-0">
                        <FileText className="w-4 h-4 text-blue-400 shrink-0" />
                        <span className="text-sm font-mono text-gray-300 truncate" title={file.path}>{file.name}</span>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          onClick={() => void handlePreviewCSV(file)}
                          className="px-3 py-1.5 bg-blue-500/10 text-blue-400 hover:bg-blue-500/20 border border-blue-500/30 rounded text-xs font-medium transition-all hover:scale-105 flex items-center gap-1.5"
                        >
                          {previewingPath === file.path ? <Loader2 className="w-3 h-3 animate-spin" /> : <Eye className="w-3 h-3" />}
                          查看详情
                        </button>
                        <button
                          onClick={() => downloadFile(file.path)}
                          className="px-3 py-1.5 bg-green-500/10 text-green-400 hover:bg-green-500/20 border border-green-500/30 rounded text-xs font-medium transition-all hover:scale-105 flex items-center gap-1.5"
                        >
                          <Download className="w-3 h-3" />
                          下载
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="p-3 border-t border-purple-500/20 bg-gradient-to-r from-gray-800/30 to-gray-900/30 rounded-b-xl shrink-0">
              <div className="flex items-center justify-between">
                <div className="text-xs text-gray-500">
                  点击文件查看详细数据内容
                </div>
                <button
                  onClick={() => handleDownloadFiles(missionPreview.files)}
                  className="px-3 py-1.5 bg-gradient-to-r from-green-500 to-emerald-500 hover:from-green-600 hover:to-emerald-600 text-white rounded text-xs font-medium transition-all hover:scale-105 shadow-lg hover:shadow-green-500/30 flex items-center gap-1.5"
                >
                  <Download className="w-3 h-3" />
                  下载全部文件
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {csvPreview && (
        <div
          className="fixed inset-0 bg-black/80 backdrop-blur-sm flex items-center justify-center z-50 p-4 animate-in fade-in duration-150"
          onClick={() => setCsvPreview(null)}
        >
          <div
            className="bg-gradient-to-br from-gray-900 to-gray-950 rounded-xl border border-purple-500/30 max-w-6xl w-full max-h-[85vh] flex flex-col shadow-2xl shadow-purple-500/20 animate-in zoom-in-95 duration-150"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="p-4 border-b border-purple-500/20 bg-gradient-to-r from-gray-800/50 to-gray-900/50 flex items-center justify-between rounded-t-xl shrink-0">
              <div>
                <div className="flex items-center gap-3 mb-1">
                  <div className="w-2 h-2 bg-green-400 rounded-full animate-pulse shadow-lg shadow-green-400/50" />
                  <h3 className="text-sm font-semibold text-gray-200">CSV 文件预览</h3>
                </div>
                <div className="text-xs text-gray-400 font-mono" title={csvPreview.path}>{csvPreview.fileName}</div>
              </div>
              <div className="flex items-center gap-3">
                <div className="text-xs text-gray-400">
                  总行数: <span className="text-green-400 font-semibold">{csvPreview.totalRows.toLocaleString()}</span>
                  <span className="text-gray-500 ml-2">(显示前 {csvPreview.rows.length} 行)</span>
                </div>
                <button
                  onClick={() => setCsvPreview(null)}
                  className="text-gray-400 hover:text-gray-200 hover:bg-gray-700/50 p-1.5 rounded transition-all hover:scale-110"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-auto p-4">
              <div className="min-w-full">
                <table className="w-full border-collapse">
                  <thead className="bg-gradient-to-r from-gray-800 to-gray-900 sticky top-0 z-10">
                    <tr>
                      <th className="px-3 py-2 text-left text-xs font-semibold text-gray-300 border border-gray-700/50 bg-gray-800/80 backdrop-blur-sm w-12">
                        #
                      </th>
                      {csvPreview.columns.map((header) => (
                        <th
                          key={header}
                          className="px-3 py-2 text-left text-xs font-semibold text-gray-300 border border-gray-700/50 bg-gray-800/80 backdrop-blur-sm"
                          style={{ maxWidth: '200px', minWidth: '100px' }}
                        >
                          {header}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-700/30">
                    {csvPreview.rows.map((row, rowIdx) => (
                      <tr
                        key={`${csvPreview.path}-${rowIdx}`}
                        className="hover:bg-gray-800/30 transition-colors"
                      >
                        <td className="px-3 py-2 text-xs text-gray-500 border border-gray-700/30 font-mono">
                          {rowIdx + 1}
                        </td>
                        {csvPreview.columns.map((column) => {
                          const cell = String(row[column] || '');
                          return (
                            <td
                              key={`${column}-${rowIdx}`}
                              className="px-3 py-2 text-xs text-gray-400 border border-gray-700/30"
                              style={{ maxWidth: '200px' }}
                            >
                              <div className="truncate" title={cell}>
                                {cell}
                              </div>
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="p-3 border-t border-purple-500/20 bg-gradient-to-r from-gray-800/30 to-gray-900/30 rounded-b-xl shrink-0">
              <div className="text-xs text-gray-500 text-center">
                使用横向滚动查看更多列，鼠标悬停查看完整内容
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
