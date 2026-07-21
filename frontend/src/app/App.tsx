import { useCallback, useEffect, useState } from 'react';
import { Toaster, toast } from 'sonner';
import Header from './components/Header';
import Sidebar from './components/Sidebar';
import MainContent from './components/MainContent';
import { api, type Session } from './api';

function pickSession(session: Pick<Session, 'id' | 'claude_session_id'> | null) {
  return {
    localSessionId: session?.id ?? null,
    claudeSessionId: session?.claude_session_id ?? null,
  };
}

function normalizeSessions(sessions: Session[] | undefined | null) {
  return Array.isArray(sessions) ? sessions : [];
}

export default function App() {
  const [activeTab, setActiveTab] = useState<string>('conversations');
  const [showBrowserView, setShowBrowserView] = useState(false);
  const [localSessionId, setLocalSessionId] = useState<string | null>(null);
  const [claudeSessionId, setClaudeSessionId] = useState<string | null>(null);
  const [dataRefreshKey, setDataRefreshKey] = useState(0);
  const [conversationRefreshKey, setConversationRefreshKey] = useState(0);
  const [connectedProfileId, setConnectedProfileId] = useState<string | null>(null);

  const syncSelectedSession = useCallback((session: Pick<Session, 'id' | 'claude_session_id'> | null) => {
    const next = pickSession(session);
    setLocalSessionId(next.localSessionId);
    setClaudeSessionId(next.claudeSessionId);
  }, []);

  const refreshDataPanels = useCallback(() => {
    setDataRefreshKey((key) => key + 1);
  }, []);

  const refreshConversations = useCallback(() => {
    setConversationRefreshKey((key) => key + 1);
  }, []);

  const refreshAll = useCallback(() => {
    refreshDataPanels();
    refreshConversations();
  }, [refreshConversations, refreshDataPanels]);

  useEffect(() => {
    let cancelled = false;

    const initSessions = async () => {
      try {
        let sessions = normalizeSessions((await api.listSessions()).sessions);

        if (!sessions.length) {
          const created = await api.createSession();
          sessions = normalizeSessions((await api.listSessions()).sessions);
          if (!sessions.length) {
            sessions = [{
              id: created.id,
              title: 'New conversation',
              claude_session_id: null,
              created_at: Date.now(),
              updated_at: Date.now(),
            }];
          }
          refreshConversations();
        }

        if (!cancelled) {
          syncSelectedSession(sessions[0] ?? null);
        }
      } catch (error: any) {
        if (!cancelled) {
          toast.error(error.message || '初始化会话失败');
        }
      }
    };

    void initSessions();

    return () => {
      cancelled = true;
    };
  }, [refreshConversations, syncSelectedSession]);

  const handleNewConversation = useCallback(async () => {
    try {
      const created = await api.createSession();
      syncSelectedSession({ id: created.id, claude_session_id: null });
      setActiveTab('conversations');
      refreshConversations();
    } catch (error: any) {
      toast.error(error.message || '创建会话失败');
    }
  }, [refreshConversations, syncSelectedSession]);

  const handleSelectConversation = useCallback(async (id: string | null) => {
    if (!id) {
      syncSelectedSession(null);
      return;
    }

    setLocalSessionId(id);

    try {
      const data = await api.listSessions();
      const session = normalizeSessions(data.sessions).find((item) => item.id === id);
      syncSelectedSession(session ? { id: session.id, claude_session_id: session.claude_session_id } : { id, claude_session_id: null });
    } catch {
      syncSelectedSession({ id, claude_session_id: null });
    }
  }, [syncSelectedSession]);

  const handleConnectProfile = useCallback((profileId: string) => {
    setConnectedProfileId(profileId);
    setShowBrowserView(true);
  }, []);

  return (
    <div className="h-screen w-screen bg-gradient-to-br from-[#0a0a0a] via-[#0d0510] to-[#0a0a0a] text-gray-100 flex flex-col overflow-hidden relative">
      {/* Background decoration */}
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <div className="absolute top-0 left-1/4 w-96 h-96 bg-purple-500/5 rounded-full blur-3xl animate-[float_6s_ease-in-out_infinite]" />
        <div className="absolute bottom-0 right-1/4 w-96 h-96 bg-pink-500/5 rounded-full blur-3xl animate-[float_8s_ease-in-out_infinite]" />
        <div className="absolute top-1/2 left-1/2 w-96 h-96 bg-blue-500/3 rounded-full blur-3xl animate-[float_10s_ease-in-out_infinite]" />

        {/* Grid Pattern */}
        <div className="absolute inset-0 bg-[linear-gradient(to_right,#4f46e510_1px,transparent_1px),linear-gradient(to_bottom,#4f46e510_1px,transparent_1px)] bg-[size:4rem_4rem] [mask-image:radial-gradient(ellipse_80%_50%_at_50%_0%,#000_70%,transparent_100%)]" />
      </div>

      <Header
        showBrowserView={showBrowserView}
        onToggleBrowserView={() => setShowBrowserView(!showBrowserView)}
        onNewConversation={handleNewConversation}
        onRefresh={refreshAll}
      />

      <div className="flex flex-1 overflow-hidden relative">
        <Sidebar
          activeTab={activeTab}
          onTabChange={setActiveTab}
          selectedConversationId={localSessionId}
          onSelectConversation={handleSelectConversation}
          dataRefreshKey={dataRefreshKey}
          conversationRefreshKey={conversationRefreshKey}
          onConnectProfile={handleConnectProfile}
        />

        <MainContent
          showBrowserView={showBrowserView}
          onCloseBrowserView={() => { setShowBrowserView(false); setConnectedProfileId(null); }}
          localSessionId={localSessionId}
          claudeSessionId={claudeSessionId}
          onClaudeSessionId={setClaudeSessionId}
          onConversationRefresh={refreshConversations}
          connectedProfileId={connectedProfileId}
        />
      </div>

      <Toaster position="bottom-right" />
    </div>
  );
}
