import { useEffect, useState } from 'react';
import { X, Clock, MessageSquare } from 'lucide-react';
import { toast } from 'sonner';
import { api, type Session } from '../../api';

interface ConversationsListProps {
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  refreshKey?: number;
}

export default function ConversationsList({ selectedId, onSelect, refreshKey }: ConversationsListProps) {
  const [conversations, setConversations] = useState<Session[]>([]);
  const [loading, setLoading] = useState(true);
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  const normalizeSessions = (sessions: Session[] | undefined | null) => (
    Array.isArray(sessions) ? sessions : []
  );

  const loadSessions = async () => {
    try {
      setLoading(true);
      const data = await api.listSessions();
      setConversations(normalizeSessions(data.sessions));
    } catch {
      setConversations([]);
      toast.error('加载会话列表失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadSessions();
  }, [refreshKey]);

  const handleNew = async () => {
    try {
      const data = await api.createSession();
      onSelect(data.id);
      await loadSessions();
    } catch {
      toast.error('创建会话失败');
    }
  };

  const handleDelete = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();

    try {
      await api.deleteSession(id);
      let sessions = normalizeSessions((await api.listSessions()).sessions);

      if (!sessions.length) {
        const created = await api.createSession();
        sessions = normalizeSessions((await api.listSessions()).sessions);
        onSelect(created.id);
      } else if (selectedId === id) {
        onSelect(sessions[0].id);
      }

      setConversations(sessions);
      toast.success('对话已删除');
    } catch {
      toast.error('删除失败');
    }
  };

  const formatTime = (ts: number) => {
    const diff = Date.now() - ts;
    if (diff < 60000) return '刚刚';
    if (diff < 3600000) return `${Math.floor(diff / 60000)}分钟前`;
    if (diff < 86400000) return `${Math.floor(diff / 3600000)}小时前`;
    return new Date(ts).toLocaleDateString('zh-CN', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  };

  if (loading) {
    return <div className="p-4 space-y-2">{[1, 2, 3].map((i) => <div key={i} className="h-16 bg-gray-800/20 rounded-lg animate-pulse" />)}</div>;
  }

  return (
    <div className="p-4 space-y-2">
      <button onClick={handleNew} className="w-full px-3 py-2.5 bg-gradient-to-r from-purple-500/10 to-pink-500/10 border border-purple-500/30 rounded-lg text-sm text-purple-300 hover:from-purple-500/20 hover:to-pink-500/20 transition-all hover:scale-[1.02] font-medium">
        + 新对话
      </button>

      {conversations.length === 0 ? (
        <div className="text-center py-12 relative">
          <div className="absolute inset-0 flex items-center justify-center"><div className="w-32 h-32 bg-purple-500/5 rounded-full blur-3xl" /></div>
          <div className="w-16 h-16 mx-auto mb-3 rounded-full bg-gradient-to-br from-purple-500/10 to-pink-500/10 border border-purple-500/20 flex items-center justify-center relative shadow-lg shadow-purple-500/10">
            <MessageSquare className="w-8 h-8 text-gray-500" />
          </div>
          <div className="text-gray-500 text-sm relative">暂无对话</div>
        </div>
      ) : conversations.map((conv) => (
        <div
          key={conv.id}
          onClick={() => onSelect(conv.id)}
          onMouseEnter={() => setHoveredId(conv.id)}
          onMouseLeave={() => setHoveredId(null)}
          className={`p-3 rounded-lg cursor-pointer transition-all relative group overflow-hidden hover:scale-[1.02] ${
            selectedId === conv.id
              ? 'bg-gradient-to-br from-blue-500/20 via-cyan-500/15 to-blue-500/10 border border-blue-500/50 shadow-lg shadow-blue-500/20'
              : 'bg-gradient-to-br from-gray-800/30 to-gray-900/20 hover:from-gray-800/50 hover:to-gray-900/30 border border-transparent hover:border-gray-700/50 hover:shadow-md hover:shadow-purple-500/5'
          }`}
        >
          {selectedId === conv.id && (
            <>
              <div className="absolute inset-0 bg-gradient-to-r from-transparent via-blue-500/10 to-transparent animate-[shimmer_3s_infinite] pointer-events-none" />
              <div className="absolute top-1 right-1 w-1.5 h-1.5 bg-blue-400 rounded-full animate-pulse shadow-lg shadow-blue-400/50" />
            </>
          )}
          <div className="pr-8 relative z-10">
            <div className={`text-sm font-semibold mb-1.5 line-clamp-2 leading-relaxed ${selectedId === conv.id ? 'text-blue-200' : 'text-gray-100'}`}>
              {conv.title || 'New conversation'}
            </div>
            <div className="flex items-center gap-1 text-xs text-gray-500">
              <Clock className="w-3 h-3" />
              <span className="tabular-nums">{formatTime(conv.updated_at)}</span>
            </div>
          </div>
          {hoveredId === conv.id && (
            <button onClick={(e) => handleDelete(conv.id, e)} className="absolute top-2 right-2 p-1.5 bg-red-500/10 text-red-400 rounded hover:bg-red-500/20 transition-colors">
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      ))}
    </div>
  );
}
