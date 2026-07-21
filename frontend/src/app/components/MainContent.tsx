import React, { useEffect, useRef, useState } from 'react';
import { X, Send, ChevronDown, Copy, Check, Monitor, Loader2, Maximize2, Minimize2 } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { toast } from 'sonner';
import { api, getCurrentAppBase } from '../api';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  toolCalls?: ToolCall[];
}

interface ToolCall {
  id: string;
  name: string;
  status: 'running' | 'completed' | 'error';
  params?: any;
  result?: any;
}

interface MainContentProps {
  showBrowserView: boolean;
  onCloseBrowserView: () => void;
  localSessionId: string | null;
  claudeSessionId: string | null;
  onClaudeSessionId: (id: string | null) => void;
  onConversationRefresh?: () => void;
  connectedProfileId?: string | null;
}

function buildBrowserViewUrl(profileId?: string | null) {
  if (typeof window === 'undefined') return '';
  const currentAppBase = getCurrentAppBase();

  if (profileId) {
    // Profile-specific VNC via token-based websockify
    if (currentAppBase) {
      // Accessing through nginx proxy — use pvnc path (works for both HTTP and HTTPS)
      const base = `${currentAppBase}/pvnc/`;
      const wsPath = `${base}websockify?token=${profileId}`.replace(/^\//, '');
      return `${base}vnc.html?autoconnect=true&reconnect=true&resize=scale&quality=6&path=${encodeURIComponent(wsPath)}`;
    }
    // Direct access — connect to websockify port
    const loc = window.location;
    const base = `http://${loc.hostname}:6081/`;
    const wsPath = `websockify?token=${profileId}`;
    return `${base}vnc.html?autoconnect=true&reconnect=true&resize=scale&quality=6&path=${encodeURIComponent(wsPath)}`;
  }

  // Default VNC
  if (currentAppBase) {
    const base = `${currentAppBase}/vnc/`;
    const wsPath = `${base}websockify`.replace(/^\//, '');
    return `${base}vnc.html?autoconnect=true&reconnect=true&resize=scale&quality=6&path=${encodeURIComponent(wsPath)}`;
  }
  const loc = window.location;
  const base = `http://${loc.hostname}:6080/`;
  const wsPath = `websockify`;
  return `${base}vnc.html?autoconnect=true&reconnect=true&resize=scale&quality=6&path=${encodeURIComponent(wsPath)}`;
}

export default function MainContent({
  showBrowserView,
  onCloseBrowserView,
  localSessionId,
  claudeSessionId,
  onClaudeSessionId,
  onConversationRefresh,
  connectedProfileId,
}: MainContentProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [browserViewUrl, setBrowserViewUrl] = useState('');
  const [isFullscreen, setIsFullscreen] = useState(false);
  const browserContainerRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isStreaming]);

  useEffect(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;
    textarea.style.height = 'auto';
    textarea.style.height = `${Math.min(textarea.scrollHeight, 120)}px`;
  }, [input]);

  useEffect(() => {
    if (!showBrowserView) return;
    setBrowserViewUrl(buildBrowserViewUrl(connectedProfileId));
  }, [showBrowserView, localSessionId, connectedProfileId]);

  useEffect(() => {
    let cancelled = false;

    const loadHistory = async () => {
      if (!localSessionId) {
        setMessages([]);
        return;
      }

      setLoadingHistory(true);
      try {
        const data = await api.getMessages(localSessionId);
        if (cancelled) return;
        const loaded: ChatMessage[] = data.messages.map((message) => ({
          id: `${message.ts}-${message.role}`,
          role: message.role,
          content: message.content,
        }));
        setMessages(loaded);
      } catch {
        if (!cancelled) {
          setMessages([]);
          toast.error('加载历史消息失败');
        }
      } finally {
        if (!cancelled) {
          setLoadingHistory(false);
        }
      }
    };

    void loadHistory();

    return () => {
      cancelled = true;
    };
  }, [localSessionId]);

  const handleSend = async () => {
    if (!input.trim() || isStreaming) return;
    if (loadingHistory) return;
    if (!localSessionId) {
      toast.error('会话尚未初始化，请稍后再试');
      return;
    }

    const userContent = input.trim();
    const isFirstMessage = messages.length === 0;
    const userMessage: ChatMessage = {
      id: `user-${Date.now()}`,
      role: 'user',
      content: userContent,
    };
    const assistantId = `assistant-${Date.now()}`;

    setInput('');
    setMessages((prev) => [...prev, userMessage, {
      id: assistantId,
      role: 'assistant',
      content: '',
      toolCalls: [],
    }]);
    setIsStreaming(true);

    let fullText = '';
    let errorText = '';
    let capturedClaudeSessionId = claudeSessionId;
    const pendingToolIds: string[] = [];
    const toolCalls: ToolCall[] = [];

    const updateAssistantMessage = (updater: (message: ChatMessage) => ChatMessage) => {
      setMessages((prev) => prev.map((message) => (
        message.id === assistantId ? updater(message) : message
      )));
    };

    const applyAssistantContent = (nextContent: string) => {
      updateAssistantMessage((message) => ({ ...message, content: nextContent }));
    };

    const applyToolCalls = () => {
      updateAssistantMessage((message) => ({ ...message, toolCalls: [...toolCalls] }));
    };

    const handleSseBlock = (block: string) => {
      let eventType = '';
      let eventData = '';

      for (const line of block.split('\n')) {
        if (line.startsWith('event: ')) {
          eventType = line.slice(7).trim();
        } else if (line.startsWith('data: ')) {
          eventData += line.slice(6).trim();
        }
      }

      let data: any = {};
      if (eventData) {
        try {
          data = JSON.parse(eventData);
        } catch {
          return;
        }
      }

      // Backend sends events without "event:" field, use data.type as fallback
      if (!eventType && data.type) {
        eventType = data.type;
      }

      if (!eventType) return;

      switch (eventType) {
        case 'session': {
          if (data.session_id) {
            capturedClaudeSessionId = data.session_id;
            onClaudeSessionId(data.session_id);
          }
          break;
        }
        case 'text': {
          const nextText = typeof data.text === 'string' ? data.text : '';
          if (!nextText) break;
          fullText = nextText.startsWith(fullText) ? nextText : fullText + nextText;
          applyAssistantContent(fullText);
          break;
        }
        case 'tool_start': {
          const toolId = `tool-${Date.now()}-${toolCalls.length}`;
          pendingToolIds.push(toolId);
          toolCalls.push({
            id: toolId,
            name: data.name || 'unknown',
            status: 'running',
            params: data.input,
          });
          applyToolCalls();
          break;
        }
        case 'tool_result': {
          const toolId = pendingToolIds.shift();
          const target = toolCalls.find((tool) => tool.id === toolId) || toolCalls[toolCalls.length - 1];
          if (target) {
            target.status = 'completed';
            target.result = data.result;
          } else {
            toolCalls.push({
              id: `tool-${Date.now()}-${toolCalls.length}`,
              name: data.name || 'unknown',
              status: 'completed',
              result: data.result,
            });
          }
          applyToolCalls();
          break;
        }
        case 'error': {
          errorText = data.error || '未知错误';
          break;
        }
        case 'done': {
          if (data.session_id) {
            capturedClaudeSessionId = data.session_id;
            onClaudeSessionId(data.session_id);
          }
          break;
        }
        default:
          break;
      }
    };

    try {
      const response = await api.chat(userContent, claudeSessionId || undefined);
      if (!response.ok) {
        const error = await response.json().catch(() => ({ error: response.statusText }));
        throw new Error(error.error || response.statusText);
      }
      if (!response.body) {
        throw new Error('聊天响应为空');
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      const flushBuffer = (force = false) => {
        const blocks = buffer.split('\n\n');
        if (!force) {
          buffer = blocks.pop() || '';
        } else {
          buffer = '';
        }
        for (const block of blocks) {
          if (block.trim()) {
            handleSseBlock(block);
          }
        }
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n');
        flushBuffer();
      }

      buffer += decoder.decode();
      flushBuffer(true);
    } catch (error: any) {
      errorText = error.message || '连接失败';
    } finally {
      const assistantContent = errorText
        ? (fullText ? `${fullText}\n\n**错误**: ${errorText}` : `**错误**: ${errorText}`)
        : (fullText || '(无回复)');

      applyAssistantContent(assistantContent);
      setIsStreaming(false);

      const updates: Record<string, string> = {};
      if (capturedClaudeSessionId) {
        updates.claude_session_id = capturedClaudeSessionId;
      }
      if (isFirstMessage) {
        updates.title = userContent.length > 50 ? `${userContent.slice(0, 50)}…` : userContent;
      }

      try {
        await Promise.all([
          api.addMessages(localSessionId, [
            { role: 'user', content: userContent, ts: Date.now() },
            { role: 'assistant', content: assistantContent, ts: Date.now() },
          ]),
          Object.keys(updates).length ? api.updateSession(localSessionId, updates) : Promise.resolve(),
        ]);
        onConversationRefresh?.();
      } catch {
        toast.error('保存会话失败');
      }
    }
  };

  const toggleFullscreen = () => {
    const el = browserContainerRef.current;
    if (!el) return;
    if (!document.fullscreenElement) {
      el.requestFullscreen().then(() => setIsFullscreen(true)).catch(() => {});
    } else {
      document.exitFullscreen().then(() => setIsFullscreen(false)).catch(() => {});
    }
  };

  useEffect(() => {
    const handler = () => setIsFullscreen(!!document.fullscreenElement);
    document.addEventListener('fullscreenchange', handler);
    return () => document.removeEventListener('fullscreenchange', handler);
  }, []);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void handleSend();
    }
  };

  return (
    <main className="flex-1 flex flex-col bg-gradient-to-br from-[#0a0a0a] via-[#0d0510] to-[#0a0a0a] overflow-hidden">
      {showBrowserView && (
        <div ref={browserContainerRef} className={`bg-gradient-to-br from-gray-900 to-gray-950 border-b border-purple-500/20 shadow-2xl shadow-purple-500/10 shrink-0 flex flex-col ${isFullscreen ? 'h-screen' : 'h-64 md:h-96 lg:h-[420px]'}`}>
          <div className="h-10 bg-gradient-to-r from-gray-800/50 via-purple-900/20 to-gray-800/50 border-b border-gray-700 flex items-center justify-between px-4">
            <span className="text-xs text-gray-400 font-semibold">
              {connectedProfileId ? `浏览器视图 — ${connectedProfileId}` : '浏览器实时视图 (noVNC)'}
            </span>
            <div className="flex items-center gap-1">
              <button
                onClick={toggleFullscreen}
                className="p-1 text-gray-400 hover:text-gray-200 hover:bg-gray-700 rounded transition-colors"
                title={isFullscreen ? '退出全屏' : '全屏'}
              >
                {isFullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
              </button>
              <button
                onClick={onCloseBrowserView}
                className="p-1 text-gray-400 hover:text-gray-300 hover:bg-gray-700 rounded transition-colors"
                title="关闭"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>
          <div className="flex-1 bg-black relative overflow-hidden">
            {browserViewUrl ? (
              <iframe
                title="Arachne Browser View"
                src={browserViewUrl}
                className="w-full h-full border-0 bg-black"
                allowFullScreen
              />
            ) : (
              <div className="absolute inset-0 flex items-center justify-center text-gray-500">
                <div className="text-center">
                  <Loader2 className="w-8 h-8 mx-auto mb-3 animate-spin text-purple-400/60" />
                  <div className="text-sm">正在加载浏览器视图...</div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      <div className="flex-1 overflow-y-auto p-4 md:p-6 space-y-3">
        {loadingHistory && (
          <div className="flex items-center justify-center py-10 text-sm text-gray-500 gap-2">
            <Loader2 className="w-4 h-4 animate-spin" />
            正在加载历史消息...
          </div>
        )}

        {!loadingHistory && messages.length === 0 && (
          <div className="h-full flex items-center justify-center text-center text-gray-500 px-6">
            <div>
              <div className="w-20 h-20 mx-auto mb-4 rounded-2xl bg-gradient-to-br from-purple-500/10 to-pink-500/10 border border-purple-500/20 flex items-center justify-center shadow-xl shadow-purple-500/10">
                <Monitor className="w-10 h-10 text-purple-400/40" />
              </div>
              <div className="text-base text-gray-300 mb-2">开始新的对话</div>
              <div className="text-sm text-gray-500">输入需求后，Arachne 会通过真实 Claude 会话返回结果。</div>
            </div>
          </div>
        )}

        {messages.map((message) => (
          <div key={message.id}>
            {message.role === 'user' ? (
              <div className="flex justify-end group">
                <div className="max-w-2xl bg-gradient-to-br from-blue-500/30 via-cyan-500/25 to-blue-500/20 border border-blue-500/40 rounded-2xl px-4 py-3 text-base leading-relaxed text-gray-100 shadow-lg shadow-blue-500/10 hover:shadow-blue-500/30 transition-all break-words relative overflow-hidden group-hover:scale-[1.02]">
                  <div className="absolute top-0 right-0 w-20 h-20 bg-white/5 rounded-full blur-2xl opacity-0 group-hover:opacity-100 transition-opacity" />
                  <div className="relative">{message.content}</div>
                </div>
              </div>
            ) : (
              message.content || message.toolCalls?.length ? (
                <div className="flex justify-start group">
                  <div className="max-w-2xl space-y-3 group-hover:scale-[1.01] transition-transform">
                    {message.toolCalls?.map((tool, idx) => (
                      <ToolCallCard key={tool.id || idx} tool={tool} />
                    ))}

                    {message.content && (
                      <div className="bg-gradient-to-br from-gray-800/40 via-gray-800/30 to-gray-900/40 border border-gray-700/50 rounded-2xl px-4 py-3 text-base leading-relaxed shadow-lg hover:shadow-purple-500/10 transition-all backdrop-blur-sm relative overflow-hidden">
                        <div className="absolute top-0 left-0 w-20 h-20 bg-purple-500/5 rounded-full blur-2xl opacity-0 group-hover:opacity-100 transition-opacity" />
                        <div className="relative">
                          <MarkdownContent content={message.content} />
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              ) : null
            )}
          </div>
        ))}

        {isStreaming && (
          <div className="flex justify-start">
            <div className="bg-gradient-to-br from-gray-800/40 via-purple-900/20 to-gray-900/40 border border-gray-700/50 rounded-2xl px-4 py-3 shadow-xl shadow-purple-500/20 relative overflow-hidden">
              <div className="absolute inset-0 bg-gradient-to-r from-transparent via-purple-500/10 to-transparent animate-[shimmer_2s_infinite] pointer-events-none" />
              <div className="absolute top-0 right-0 w-16 h-16 bg-purple-500/10 rounded-full blur-2xl" />
              <div className="flex gap-1.5 relative z-10">
                <div className="w-2.5 h-2.5 bg-gradient-to-br from-purple-400 to-purple-500 rounded-full animate-bounce shadow-lg shadow-purple-400/70" style={{ animationDelay: '0ms' }} />
                <div className="w-2.5 h-2.5 bg-gradient-to-br from-pink-400 to-pink-500 rounded-full animate-bounce shadow-lg shadow-pink-400/70" style={{ animationDelay: '150ms' }} />
                <div className="w-2.5 h-2.5 bg-gradient-to-br from-purple-400 to-purple-500 rounded-full animate-bounce shadow-lg shadow-purple-400/70" style={{ animationDelay: '300ms' }} />
              </div>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      <div className="border-t border-purple-500/20 p-3 md:p-4 bg-gradient-to-r from-[#0f0f0f] via-[#110a15] to-[#0f0f0f] shrink-0 shadow-2xl shadow-purple-500/5">
        <div className="flex gap-2 items-end">
          <div className="flex-1 relative group">
            <div className="absolute inset-0 bg-gradient-to-r from-purple-500/0 via-purple-500/5 to-purple-500/0 rounded-lg opacity-0 group-focus-within:opacity-100 transition-opacity blur-xl pointer-events-none" />
            <textarea
              ref={textareaRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="输入消息... (Enter发送, Shift+Enter换行)"
              className="w-full px-4 py-3 bg-gray-800/50 border border-gray-700 rounded-lg text-sm text-gray-100 placeholder-gray-500 focus:outline-none focus:border-purple-500 focus:shadow-lg focus:shadow-purple-500/20 resize-none transition-all relative backdrop-blur-sm"
              style={{ maxHeight: '120px', minHeight: '48px' }}
              rows={1}
            />
          </div>
          <button
            onClick={() => void handleSend()}
            disabled={!input.trim() || isStreaming || !localSessionId || loadingHistory}
            className="px-4 py-3 bg-gradient-to-r from-purple-500 to-pink-500 hover:from-purple-600 hover:to-pink-600 disabled:from-gray-700 disabled:to-gray-700 disabled:text-gray-500 text-white rounded-lg transition-all shrink-0 shadow-lg hover:shadow-purple-500/30 hover:scale-105 active:scale-95 relative group"
          >
            <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/20 to-transparent opacity-0 group-hover:opacity-100 group-hover:animate-[shimmer_1s_infinite] rounded-lg pointer-events-none" />
            <Send className="w-4 h-4 relative z-10" />
          </button>
        </div>
      </div>
    </main>
  );
}

function ToolCallCard({ tool }: { tool: ToolCall }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="bg-gradient-to-br from-yellow-500/10 to-orange-500/5 border-l-2 border-yellow-500 rounded-r-lg overflow-hidden shadow-lg hover:shadow-yellow-500/10 transition-all relative group">
      <div className="absolute inset-0 bg-gradient-to-r from-transparent via-yellow-500/0 group-hover:via-yellow-500/5 to-transparent transition-all pointer-events-none" />
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full px-4 py-2 flex items-center justify-between hover:bg-yellow-500/10 transition-all relative z-10"
      >
        <div className="flex items-center gap-2">
          <span className="text-xs font-mono text-yellow-300">{tool.name}</span>
          <span className={`text-xs ${
            tool.status === 'running' ? 'text-blue-400' :
            tool.status === 'completed' ? 'text-green-400' :
            'text-red-400'
          }`}>
            {tool.status === 'running' ? '运行中...' :
             tool.status === 'completed' ? '完成' : '错误'}
          </span>
        </div>
        <ChevronDown className={`w-4 h-4 text-gray-400 transition-transform ${expanded ? 'rotate-180' : ''}`} />
      </button>

      {expanded && (
        <div className="px-4 py-2 bg-black/20 border-t border-yellow-500/20 space-y-2">
          {tool.params && (
            <div>
              <div className="text-xs text-gray-400 mb-1">参数:</div>
              <pre className="text-xs text-gray-300 font-mono bg-black/30 p-2 rounded overflow-x-auto">
                {JSON.stringify(tool.params, null, 2)}
              </pre>
            </div>
          )}
          {tool.result && (
            <div>
              <div className="text-xs text-gray-400 mb-1">返回:</div>
              <pre className="text-xs text-gray-300 font-mono bg-black/30 p-2 rounded overflow-x-auto whitespace-pre-wrap break-words">
                {typeof tool.result === 'string' ? tool.result : JSON.stringify(tool.result, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function MarkdownContent({ content }: { content: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        h1: ({ children }) => (
          <h1 className="text-2xl font-bold mb-4 pb-2 border-l-4 border-purple-500 pl-3 text-gray-100 bg-gradient-to-r from-purple-500/5 to-transparent pr-3 py-1 rounded-r shadow-lg shadow-purple-500/5">
            {children}
          </h1>
        ),
        h2: ({ children }) => (
          <h2 className="text-xl font-bold mb-3 pb-2 border-l-4 border-blue-500 pl-3 text-gray-100 bg-gradient-to-r from-blue-500/5 to-transparent pr-3 py-1 rounded-r shadow-lg shadow-blue-500/5">
            {children}
          </h2>
        ),
        h3: ({ children }) => (
          <h3 className="text-lg font-semibold mb-2 border-l-4 border-green-500 pl-3 text-gray-100 bg-gradient-to-r from-green-500/5 to-transparent pr-3 py-1 rounded-r shadow-lg shadow-green-500/5">
            {children}
          </h3>
        ),
        code({ inline, className, children, ...props }: any) {
          const match = /language-(\w+)/.exec(className || '');
          const [copied, setCopied] = React.useState(false);

          const handleCopy = () => {
            navigator.clipboard.writeText(String(children));
            setCopied(true);
            setTimeout(() => setCopied(false), 2000);
          };

          return !inline && match ? (
            <div className="relative group my-3 rounded-lg overflow-hidden border border-gray-700/50 shadow-lg">
              <div className="flex items-center justify-between bg-gradient-to-r from-gray-800 via-gray-850 to-gray-900 px-3 py-2 border-b border-gray-700/50">
                <div className="text-xs text-purple-400 font-semibold flex items-center gap-2">
                  <div className="w-1 h-1 bg-purple-400 rounded-full animate-pulse shadow-lg shadow-purple-400/50" />
                  {match[1]}
                </div>
                <button
                  onClick={handleCopy}
                  className={`p-1 rounded transition-all border ${
                    copied
                      ? 'bg-green-500/20 text-green-400 border-green-500/30'
                      : 'bg-gray-700 hover:bg-gray-600 text-gray-300 border-gray-600 hover:border-gray-500'
                  }`}
                >
                  {copied ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                </button>
              </div>
              <SyntaxHighlighter
                style={vscDarkPlus}
                language={match[1]}
                PreTag="div"
                className="!mt-0 !mb-0 text-sm !bg-[#1e1e1e]"
                {...props}
              >
                {String(children).replace(/\n$/, '')}
              </SyntaxHighlighter>
            </div>
          ) : (
            <code className="px-1.5 py-0.5 bg-purple-500/10 border border-purple-500/20 rounded text-purple-300 font-mono text-sm" {...props}>
              {children}
            </code>
          );
        },
        p: ({ children }) => <p className="mb-3 last:mb-0 text-gray-200 leading-relaxed text-[15px]">{children}</p>,
        ul: ({ children }) => <ul className="mb-3 ml-4 space-y-1.5 text-gray-200">{children}</ul>,
        ol: ({ children }) => <ol className="mb-3 ml-4 space-y-1.5 text-gray-200 list-decimal">{children}</ol>,
        li: ({ children }) => <li className="text-gray-200 leading-relaxed">{children}</li>,
        strong: ({ children }) => <strong className="font-semibold text-white">{children}</strong>,
        blockquote: ({ children }) => (
          <blockquote className="border-l-4 border-gray-600 pl-4 py-2 my-3 text-gray-300 italic bg-gradient-to-r from-gray-800/40 to-transparent rounded-r shadow-inner">
            {children}
          </blockquote>
        ),
        table: ({ children }) => (
          <div className="overflow-x-auto my-3 rounded-lg border border-gray-700/50 shadow-lg">
            <table className="min-w-full">{children}</table>
          </div>
        ),
        thead: ({ children }) => <thead className="bg-gradient-to-r from-gray-800 to-gray-900">{children}</thead>,
        tbody: ({ children }) => <tbody className="divide-y divide-gray-700">{children}</tbody>,
        tr: ({ children }) => <tr>{children}</tr>,
        th: ({ children }) => (
          <th className="px-3 py-2 text-left text-xs font-semibold text-gray-300 border border-gray-700">
            {children}
          </th>
        ),
        td: ({ children }) => (
          <td className="px-3 py-2 text-sm text-gray-400 border border-gray-700 tabular-nums">
            {children}
          </td>
        ),
        a: ({ children, href }) => (
          <a href={href} className="text-blue-400 hover:text-blue-300 underline" target="_blank" rel="noopener noreferrer">
            {children}
          </a>
        ),
      }}
    >
      {content}
    </ReactMarkdown>
  );
}
