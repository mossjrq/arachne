import { useCallback, useEffect, useState } from 'react';
import { Plus, Play, Square, ExternalLink, Trash2, Pencil, ChevronDown, ChevronRight, Globe, Loader2 } from 'lucide-react';
import { toast } from 'sonner';
import { api, type BrowserPlatform, type BrowserAccount } from '../../api';

interface BrowserProfilesProps {
  refreshKey?: number;
  onConnect?: (accountId: string) => void;
}

export default function BrowserProfiles({ refreshKey, onConnect }: BrowserProfilesProps) {
  const [platforms, setPlatforms] = useState<BrowserPlatform[]>([]);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [actioning, setActioning] = useState<string | null>(null);

  // Forms
  const [showAddPlatform, setShowAddPlatform] = useState(false);
  const [platName, setPlatName] = useState('');
  const [platUrl, setPlatUrl] = useState('');
  const [editPlatformId, setEditPlatformId] = useState<string | null>(null);

  const [addingAccountTo, setAddingAccountTo] = useState<string | null>(null);
  const [accName, setAccName] = useState('');

  const load = useCallback(async () => {
    try {
      const data = await api.getBrowserProfiles();
      setPlatforms(data.platforms || []);
    } catch {
      toast.error('加载失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load, refreshKey]);

  const toggleExpand = (id: string) => {
    setExpanded(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  // Platform actions
  const handleAddPlatform = async () => {
    if (!platName.trim() || !platUrl.trim()) return;
    try {
      await api.createBrowserPlatform({ name: platName.trim(), url: platUrl.trim() });
      setShowAddPlatform(false); setPlatName(''); setPlatUrl('');
      await load(); toast.success('平台已添加');
    } catch (e: any) { toast.error(e.message); }
  };

  const handleEditPlatform = async (id: string) => {
    if (!platName.trim()) return;
    try {
      await api.updateBrowserPlatform(id, { name: platName.trim(), url: platUrl.trim() || undefined });
      setEditPlatformId(null); setPlatName(''); setPlatUrl('');
      await load(); toast.success('已更新');
    } catch (e: any) { toast.error(e.message); }
  };

  const handleDeletePlatform = async (id: string) => {
    try { await api.deleteBrowserPlatform(id); await load(); toast.success('已删除'); }
    catch (e: any) { toast.error(e.message); }
  };

  // Account actions
  const handleAddAccount = async (platformId: string) => {
    if (!accName.trim()) return;
    try {
      await api.createBrowserAccount(platformId, { name: accName.trim() });
      setAddingAccountTo(null); setAccName('');
      await load(); toast.success('账号已添加');
    } catch (e: any) { toast.error(e.message); }
  };

  const handleDeleteAccount = async (platformId: string, accountId: string) => {
    try { await api.deleteBrowserAccount(platformId, accountId); await load(); toast.success('已删除'); }
    catch (e: any) { toast.error(e.message); }
  };

  const handleStart = async (platformId: string, accountId: string) => {
    setActioning(accountId);
    try { await api.startBrowserAccount(platformId, accountId); await load(); toast.success('已启动'); }
    catch (e: any) { toast.error(e.message); }
    finally { setActioning(null); }
  };

  const handleStop = async (platformId: string, accountId: string) => {
    setActioning(accountId);
    try { await api.stopBrowserAccount(platformId, accountId); await load(); toast.success('已停止'); }
    catch (e: any) { toast.error(e.message); }
    finally { setActioning(null); }
  };

  const startEditPlatform = (p: BrowserPlatform) => {
    setEditPlatformId(p.id); setPlatName(p.name); setPlatUrl(p.url);
    setShowAddPlatform(false);
  };

  if (loading) return <div className="flex items-center justify-center py-10 text-gray-500 gap-2"><Loader2 className="w-4 h-4 animate-spin" /> 加载中...</div>;

  return (
    <div className="p-3 space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-gray-300">账号管理</h2>
        <button onClick={() => { setShowAddPlatform(true); setEditPlatformId(null); setPlatName(''); setPlatUrl(''); }}
          className="flex items-center gap-1 px-2 py-1 text-xs bg-gradient-to-r from-purple-500/20 to-pink-500/20 text-purple-300 rounded border border-purple-500/30 hover:from-purple-500/30 hover:to-pink-500/30 transition-all">
          <Plus className="w-3 h-3" /> 添加平台
        </button>
      </div>

      {/* Add/Edit Platform Form */}
      {(showAddPlatform || editPlatformId) && (
        <div className="bg-gray-800/40 border border-purple-500/20 rounded-lg p-3 space-y-2">
          <div className="text-xs text-gray-400">{editPlatformId ? '编辑平台' : '添加平台'}</div>
          <input value={platName} onChange={e => setPlatName(e.target.value)} placeholder="平台名称 (如: 抖音)"
            className="w-full px-2 py-1.5 text-sm bg-gray-900/50 border border-gray-700 rounded text-gray-200 placeholder-gray-500 focus:outline-none focus:border-purple-500" />
          <input value={platUrl} onChange={e => setPlatUrl(e.target.value)} placeholder="网址 (如: https://www.douyin.com)"
            className="w-full px-2 py-1.5 text-sm bg-gray-900/50 border border-gray-700 rounded text-gray-200 placeholder-gray-500 focus:outline-none focus:border-purple-500" />
          <div className="flex gap-2">
            <button onClick={() => editPlatformId ? handleEditPlatform(editPlatformId) : handleAddPlatform()}
              className="px-3 py-1 text-xs bg-purple-500/20 text-purple-300 rounded border border-purple-500/30 hover:bg-purple-500/30">{editPlatformId ? '保存' : '添加'}</button>
            <button onClick={() => { setShowAddPlatform(false); setEditPlatformId(null); setPlatName(''); setPlatUrl(''); }}
              className="px-3 py-1 text-xs bg-gray-700/30 text-gray-400 rounded border border-gray-700 hover:bg-gray-700/50">取消</button>
          </div>
        </div>
      )}

      {platforms.length === 0 && (
        <div className="text-center py-8 text-gray-500 text-sm">暂无平台，点击"添加平台"创建</div>
      )}

      {/* Platform list */}
      {platforms.map(plat => {
        const isExpanded = expanded.has(plat.id);
        const runningCount = plat.accounts.filter(a => a.status === 'running').length;

        return (
          <div key={plat.id} className="bg-gray-800/30 border border-gray-700/50 rounded-lg overflow-hidden hover:border-purple-500/30 transition-all">
            {/* Platform header */}
            <button onClick={() => toggleExpand(plat.id)}
              className="w-full px-3 py-2.5 flex items-center gap-2 hover:bg-gray-800/40 transition-all">
              {isExpanded ? <ChevronDown className="w-4 h-4 text-gray-400 shrink-0" /> : <ChevronRight className="w-4 h-4 text-gray-400 shrink-0" />}
              <Globe className="w-4 h-4 text-purple-400 shrink-0" />
              <span className="text-sm font-medium text-gray-200 flex-1 text-left">{plat.name}</span>
              {plat.accounts.length > 0 && (
                <span className="text-xs text-gray-500">{runningCount > 0 && <span className="text-green-400">{runningCount}/</span>}{plat.accounts.length}</span>
              )}
              <button onClick={e => { e.stopPropagation(); startEditPlatform(plat); }} className="p-1 text-gray-400 hover:text-gray-200 hover:bg-gray-700 rounded" title="编辑">
                <Pencil className="w-3.5 h-3.5" />
              </button>
              <button onClick={e => { e.stopPropagation(); void handleDeletePlatform(plat.id); }} className="p-1 text-gray-400 hover:text-red-400 hover:bg-red-500/10 rounded" title="删除平台">
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </button>

            {/* Accounts */}
            {isExpanded && (
              <div className="border-t border-gray-700/50 bg-gray-900/20">
                {plat.accounts.map(acc => (
                  <div key={acc.id} className="px-3 py-2 border-b border-gray-700/30 last:border-b-0 hover:bg-gray-800/30 transition-all">
                    <div className="flex items-center gap-2 mb-1.5">
                      <div className={`w-2 h-2 rounded-full shrink-0 ${acc.status === 'running' ? 'bg-green-400 shadow-lg shadow-green-400/50' : 'bg-gray-600'}`} />
                      <span className="text-sm text-gray-200 flex-1 truncate">{acc.name}</span>
                      <button onClick={() => void handleDeleteAccount(plat.id, acc.id)} className="p-0.5 text-gray-400 hover:text-red-400" title="删除">
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                    <div className="flex items-center gap-2">
                      {acc.status === 'running' ? (
                        <>
                          <button onClick={() => void handleStop(plat.id, acc.id)} disabled={actioning === acc.id}
                            className="flex items-center gap-1 px-2 py-0.5 text-xs bg-red-500/10 text-red-400 rounded border border-red-500/30 hover:bg-red-500/20 disabled:opacity-50">
                            {actioning === acc.id ? <Loader2 className="w-3 h-3 animate-spin" /> : <Square className="w-3 h-3" />} 停止
                          </button>
                          <button onClick={() => onConnect?.(acc.id)}
                            className="flex items-center gap-1 px-2 py-0.5 text-xs bg-green-500/10 text-green-400 rounded border border-green-500/30 hover:bg-green-500/20">
                            <ExternalLink className="w-3 h-3" /> 连接
                          </button>
                          <span className="text-xs text-gray-500">:{acc.display} | CDP {acc.cdp_port}</span>
                          {acc.current_task && (
                            <span className="text-xs text-blue-300 bg-blue-500/10 px-1.5 py-0.5 rounded border border-blue-500/20 truncate max-w-[120px]" title={acc.current_task}>
                              {acc.current_task}
                            </span>
                          )}
                        </>
                      ) : (
                        <button onClick={() => void handleStart(plat.id, acc.id)} disabled={actioning === acc.id}
                          className="flex items-center gap-1 px-2 py-0.5 text-xs bg-green-500/10 text-green-400 rounded border border-green-500/30 hover:bg-green-500/20 disabled:opacity-50">
                          {actioning === acc.id ? <Loader2 className="w-3 h-3 animate-spin" /> : <Play className="w-3 h-3" />} 启动
                        </button>
                      )}
                    </div>
                  </div>
                ))}

                {/* Add account */}
                {addingAccountTo === plat.id ? (
                  <div className="px-3 py-2 flex gap-2 items-center">
                    <input value={accName} onChange={e => setAccName(e.target.value)} placeholder="账号名称" autoFocus
                      onKeyDown={e => { if (e.key === 'Enter') void handleAddAccount(plat.id); if (e.key === 'Escape') setAddingAccountTo(null); }}
                      className="flex-1 px-2 py-1 text-sm bg-gray-900/50 border border-gray-700 rounded text-gray-200 placeholder-gray-500 focus:outline-none focus:border-purple-500" />
                    <button onClick={() => void handleAddAccount(plat.id)} className="px-2 py-1 text-xs bg-purple-500/20 text-purple-300 rounded border border-purple-500/30">添加</button>
                    <button onClick={() => { setAddingAccountTo(null); setAccName(''); }} className="px-2 py-1 text-xs text-gray-400 hover:text-gray-200">取消</button>
                  </div>
                ) : (
                  <button onClick={() => { setAddingAccountTo(plat.id); setAccName(''); }}
                    className="w-full px-3 py-2 text-xs text-gray-500 hover:text-gray-300 hover:bg-gray-800/30 transition-all flex items-center gap-1">
                    <Plus className="w-3 h-3" /> 添加账号
                  </button>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
