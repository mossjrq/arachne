import { useEffect, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { toast } from 'sonner';
import { api, type AccountInfo } from '../../api';

interface AccountManagementProps {
  refreshKey?: number;
}

interface Platform {
  name: string;
  accounts: AccountInfo[];
}

export default function AccountManagement({ refreshKey }: AccountManagementProps) {
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [expandedPlatforms, setExpandedPlatforms] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);

  const loadAccounts = async () => {
    setLoading(true);
    try {
      const data = await api.getAccounts();
      const list: Platform[] = Object.entries(data.platforms).map(([name, platform]) => ({
        name,
        accounts: platform.accounts,
      }));
      setPlatforms(list);
      setExpandedPlatforms((prev) => {
        if (prev.size === 0 && list.length > 0) {
          return new Set([list[0].name]);
        }
        const next = new Set(Array.from(prev).filter((name) => list.some((platform) => platform.name === name)));
        if (next.size === 0 && list.length > 0) {
          next.add(list[0].name);
        }
        return next;
      });
    } catch (error: any) {
      toast.error(error.message || '加载账号数据失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAccounts();
  }, [refreshKey]);

  const togglePlatform = (name: string) => {
    setExpandedPlatforms((prev) => {
      const next = new Set(prev);
      if (next.has(name)) {
        next.delete(name);
      } else {
        next.add(name);
      }
      return next;
    });
  };

  const getActiveCount = (accounts: AccountInfo[]) => accounts.filter((account) => account.status === 'active').length;

  if (loading) {
    return <div className="p-4 text-sm text-gray-500">加载中...</div>;
  }

  if (platforms.length === 0) {
    return <div className="p-4 text-sm text-gray-500">暂无账号数据</div>;
  }

  return (
    <div className="p-4 space-y-2">
      {platforms.map((platform) => {
        const isExpanded = expandedPlatforms.has(platform.name);
        const activeCount = getActiveCount(platform.accounts);

        return (
          <div key={platform.name} className="bg-gradient-to-br from-gray-800/30 via-gray-800/20 to-gray-900/20 rounded-lg border border-gray-700/50 overflow-hidden hover:border-gray-600/50 transition-all hover:shadow-xl hover:shadow-purple-500/10 hover:scale-[1.01] relative group">
            <div className="absolute top-0 left-0 right-0 h-px bg-gradient-to-r from-transparent via-purple-500/30 to-transparent opacity-0 group-hover:opacity-100 transition-opacity" />
            <button
              onClick={() => togglePlatform(platform.name)}
              className="w-full px-4 py-3 flex items-center justify-between hover:bg-gradient-to-r hover:from-gray-800/50 hover:to-gray-900/50 transition-all group relative"
            >
              <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/0 group-hover:via-white/5 to-transparent transition-all pointer-events-none" />
              <div className="flex items-center gap-2 relative z-10">
                {isExpanded ? <ChevronDown className="w-4 h-4 text-gray-400" /> : <ChevronRight className="w-4 h-4 text-gray-400" />}
                <span className="text-sm font-medium text-gray-200">{platform.name}</span>
              </div>
              <span className="text-xs text-gray-400 relative z-10">
                <span className="text-green-400">{activeCount}</span>/{platform.accounts.length}
              </span>
            </button>

            {isExpanded && (
              <div className="border-t border-gray-700/50 bg-gray-900/30">
                {platform.accounts.map((account, idx) => (
                  <div
                    key={`${platform.name}-${account.account}-${idx}`}
                    className="px-4 py-3 border-b border-gray-700/30 last:border-b-0 hover:bg-gradient-to-r hover:from-gray-800/30 hover:to-transparent transition-all relative group"
                  >
                    <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/0 group-hover:via-white/5 to-transparent transition-all pointer-events-none" />
                    <div className="flex items-start justify-between mb-2 relative z-10 gap-3">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-1.5 flex-wrap">
                          <span className="text-sm font-mono font-semibold text-blue-300 truncate">{account.account}</span>
                          <span className={`text-xs px-2 py-0.5 rounded border font-medium ${
                            account.status === 'active'
                              ? 'bg-green-500/20 text-green-300 border-green-500/30 shadow-sm shadow-green-500/20'
                              : 'bg-gray-500/20 text-gray-400 border-gray-500/30'
                          }`}>
                            {account.status}
                          </span>
                        </div>
                        {account.remark && (
                          <div className="text-xs text-gray-500 truncate">{account.remark}</div>
                        )}
                      </div>

                      <div className={`text-xs px-2 py-0.5 rounded border shrink-0 ${
                        account.cookie_exists
                          ? 'bg-green-500/20 text-green-300 border-green-500/30 shadow-sm shadow-green-500/20'
                          : 'bg-red-500/20 text-red-300 border-red-500/30 shadow-sm shadow-red-500/20'
                      }`}>
                        {account.cookie_exists ? 'Cookie OK' : 'No Cookie'}
                      </div>
                    </div>

                    <div className="text-xs text-gray-500 relative z-10 flex items-center gap-3 flex-wrap">
                      <span>上次使用: {account.last_used || '-'}</span>
                      <span className="text-gray-600">{account.login_type || 'unknown'}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
