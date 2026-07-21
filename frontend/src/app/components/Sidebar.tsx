import { useState, useRef, useEffect } from 'react';
import { MessageSquare, ListTodo, Globe, FileText, Settings, GripVertical } from 'lucide-react';
import ConversationsList from './sidebar/ConversationsList';
import TaskManagement from './sidebar/TaskManagement';
import InspectionLogs from './sidebar/InspectionLogs';
import Configuration from './sidebar/Configuration';
import BrowserProfiles from './sidebar/BrowserProfiles';

interface SidebarProps {
  activeTab: string;
  onTabChange: (tab: string) => void;
  selectedConversationId: string | null;
  onSelectConversation: (id: string | null) => void;
  dataRefreshKey?: number;
  conversationRefreshKey?: number;
  onConnectProfile?: (profileId: string) => void;
}

const tabs = [
  { id: 'conversations', label: '对话列表', icon: MessageSquare },
  { id: 'tasks', label: '任务管理', icon: ListTodo },
  { id: 'browsers', label: '账号管理', icon: Globe },
  { id: 'logs', label: '巡检日志', icon: FileText },
  { id: 'config', label: '配置', icon: Settings },
];

export default function Sidebar({
  activeTab,
  onTabChange,
  selectedConversationId,
  onSelectConversation,
  dataRefreshKey,
  conversationRefreshKey,
  onConnectProfile,
}: SidebarProps) {
  const minWidth = 240;
  const maxWidth = 600;
  const defaultWidth = 320;

  const [sidebarWidth, setSidebarWidth] = useState(() => {
    if (typeof window !== 'undefined') {
      const saved = localStorage.getItem('arachne-sidebar-width');
      return saved ? parseInt(saved, 10) : defaultWidth;
    }
    return defaultWidth;
  });
  const [isResizing, setIsResizing] = useState(false);
  const [isMobile, setIsMobile] = useState(false);
  const sidebarRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const checkMobile = () => {
      setIsMobile(window.innerWidth < 768);
    };

    checkMobile();
    window.addEventListener('resize', checkMobile);

    return () => window.removeEventListener('resize', checkMobile);
  }, []);

  useEffect(() => {
    if (!isResizing && !isMobile) {
      localStorage.setItem('arachne-sidebar-width', sidebarWidth.toString());
    }
  }, [sidebarWidth, isResizing, isMobile]);

  const handleMouseDown = (e: React.MouseEvent) => {
    e.preventDefault();
    setIsResizing(true);
  };

  const handleDoubleClick = () => {
    setSidebarWidth(defaultWidth);
    if (sidebarRef.current) {
      sidebarRef.current.style.transition = 'width 0.3s ease';
      setTimeout(() => {
        if (sidebarRef.current) {
          sidebarRef.current.style.transition = '';
        }
      }, 300);
    }
  };

  useEffect(() => {
    const handleMouseMove = (e: MouseEvent) => {
      if (!isResizing) return;

      const newWidth = e.clientX;
      if (newWidth >= minWidth && newWidth <= maxWidth) {
        setSidebarWidth(newWidth);
      }
    };

    const handleMouseUp = () => {
      setIsResizing(false);
    };

    if (isResizing) {
      document.addEventListener('mousemove', handleMouseMove);
      document.addEventListener('mouseup', handleMouseUp);
      document.body.style.cursor = 'col-resize';
      document.body.style.userSelect = 'none';
    }

    return () => {
      document.removeEventListener('mousemove', handleMouseMove);
      document.removeEventListener('mouseup', handleMouseUp);
      document.body.style.cursor = '';
      document.body.style.userSelect = '';
    };
  }, [isResizing]);

  return (
    <aside
      ref={sidebarRef}
      style={isMobile ? {} : { width: `${sidebarWidth}px` }}
      className={`${isMobile ? 'w-64' : ''} bg-gradient-to-b from-[#0f0f0f] via-[#0d0510] to-[#0f0f0f] border-r border-purple-500/20 flex flex-col shrink-0 shadow-2xl shadow-purple-500/5 relative transition-shadow ${
        isResizing ? 'shadow-purple-500/20' : ''
      }`}
    >
      {isResizing && (
        <div className="absolute inset-0 bg-purple-500/5 z-40 pointer-events-none" />
      )}

      <div className="flex border-b border-purple-500/20 bg-gradient-to-r from-gray-900/50 via-purple-900/10 to-gray-900/50">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          return (
            <button
              key={tab.id}
              onClick={() => onTabChange(tab.id)}
              className={`flex-1 px-2 md:px-3 py-3 text-xs font-semibold transition-all relative group ${
                activeTab === tab.id
                  ? 'text-purple-300 bg-gradient-to-b from-purple-500/10 to-purple-500/5'
                  : 'text-gray-400 hover:text-gray-200 hover:bg-gradient-to-b hover:from-gray-800/50 hover:to-transparent'
              }`}
              title={tab.label}
            >
              <Icon className={`w-4 h-4 mx-auto mb-1.5 transition-all ${activeTab === tab.id ? 'drop-shadow-[0_0_8px_rgba(168,85,247,0.6)]' : ''} group-hover:scale-110`} />
              <div className={`truncate relative text-center ${sidebarWidth < 280 ? 'hidden' : ''}`}>{tab.label}</div>
              {activeTab === tab.id && (
                <>
                  <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-gradient-to-r from-transparent via-purple-400 to-transparent" />
                  <div className="absolute bottom-0 left-1/2 -translate-x-1/2 w-1/2 h-0.5 bg-purple-400 blur-sm" />
                </>
              )}
            </button>
          );
        })}
      </div>

      <div className="flex-1 overflow-y-auto relative">
        <div className="absolute top-0 left-0 right-0 h-8 bg-gradient-to-b from-[#0f0f0f] to-transparent pointer-events-none z-10" />
        {activeTab === 'conversations' && (
          <ConversationsList
            selectedId={selectedConversationId}
            onSelect={onSelectConversation}
            refreshKey={conversationRefreshKey}
          />
        )}
        {activeTab === 'tasks' && <TaskManagement refreshKey={dataRefreshKey} />}
        {activeTab === 'browsers' && <BrowserProfiles refreshKey={dataRefreshKey} onConnect={onConnectProfile} />}
        {activeTab === 'logs' && <InspectionLogs refreshKey={dataRefreshKey} />}
        {activeTab === 'config' && <Configuration />}
      </div>

      {!isMobile && (
        <>
          <div
            onMouseDown={handleMouseDown}
            onDoubleClick={handleDoubleClick}
            className={`absolute top-0 right-0 bottom-0 w-1 cursor-col-resize group hover:w-1.5 transition-all z-50 ${
              isResizing ? 'bg-purple-500' : 'bg-transparent hover:bg-purple-500/50'
            }`}
            title="拖动调整宽度，双击重置"
          >
            <div className={`absolute top-1/2 -translate-y-1/2 right-0 translate-x-1/2 bg-gray-800 border border-purple-500/30 rounded px-0.5 py-2 opacity-0 group-hover:opacity-100 transition-opacity shadow-lg ${
              isResizing ? 'opacity-100' : ''
            }`}>
              <GripVertical className="w-3 h-3 text-purple-400" />
            </div>
          </div>

          {isResizing && (
            <div className="absolute top-4 left-1/2 -translate-x-1/2 bg-purple-500 text-white px-3 py-1 rounded-full text-xs font-semibold shadow-lg shadow-purple-500/50 z-50 pointer-events-none">
              {sidebarWidth}px
            </div>
          )}
        </>
      )}
    </aside>
  );
}
