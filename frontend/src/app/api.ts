function getAppBase() {
  if (typeof window === 'undefined') return '';

  const { pathname } = window.location;
  if (!pathname || pathname === '/') return '';

  const normalized = pathname.endsWith('/') ? pathname.slice(0, -1) : pathname;
  const lastSegment = normalized.split('/').pop() || '';

  if (lastSegment.includes('.')) {
    const base = normalized.slice(0, -(lastSegment.length + 1));
    return base || '';
  }

  return normalized;
}

export const appBase = getAppBase();
let resolvedAppBase: string | null = null;

function getAppBaseCandidates() {
  const candidates = [appBase, ''];
  return candidates.filter((candidate, index) => candidates.indexOf(candidate) === index);
}

export function getCurrentAppBase() {
  return resolvedAppBase ?? appBase;
}

async function fetchApi(path: string, options?: RequestInit): Promise<Response> {
  const candidates = resolvedAppBase === null ? getAppBaseCandidates() : [resolvedAppBase];
  let lastResponse: Response | null = null;
  let lastError: unknown = null;

  for (const candidate of candidates) {
    try {
      const response = await fetch(`${candidate}${path}`, options);

      if (response.status === 404 && candidate !== candidates[candidates.length - 1]) {
        lastResponse = response;
        continue;
      }

      resolvedAppBase = candidate;
      return response;
    } catch (error) {
      lastError = error;
      if (candidate === candidates[candidates.length - 1]) {
        throw error;
      }
    }
  }

  if (lastResponse) {
    return lastResponse;
  }

  throw lastError instanceof Error ? lastError : new Error('Request failed');
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetchApi(path, {
    headers: { 'Content-Type': 'application/json', ...options?.headers },
    ...options,
  });

  const data = await res.json().catch(() => ({ error: res.statusText }));

  if (!res.ok) {
    throw new Error(data.error || res.statusText);
  }

  if (data && typeof data === 'object' && 'ok' in data && data.ok === false) {
    throw new Error((data as { error?: string }).error || res.statusText);
  }

  return data as T;
}

// ─── Sessions ──────────────────────────────────────────────

export interface Session {
  id: string;
  title: string;
  claude_session_id: string | null;
  created_at: number;
  updated_at: number;
}

export interface Message {
  role: 'user' | 'assistant';
  content: string;
  ts: number;
}

export const api = {
  // Sessions
  listSessions: () => request<{ sessions: Session[] }>('/api/sessions'),
  createSession: () => request<{ id: string }>('/api/sessions', { method: 'POST' }),
  deleteSession: (sid: string) => request<{ ok: boolean }>(`/api/sessions/${sid}`, { method: 'DELETE' }),
  updateSession: (sid: string, data: Partial<Session>) =>
    request<{ ok: boolean }>(`/api/sessions/${sid}`, { method: 'PATCH', body: JSON.stringify(data) }),
  getMessages: (sid: string) => request<{ messages: Message[] }>(`/api/sessions/${sid}/messages`),
  addMessages: (sid: string, messages: { role: string; content: string; ts?: number }[]) =>
    request<{ ok: boolean }>(`/api/sessions/${sid}/messages`, { method: 'POST', body: JSON.stringify({ messages }) }),

  // Chat (SSE)
  chat(message: string, session_id?: string) {
    return fetchApi('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, session_id }),
    });
  },

  // Missions & Tasks
  getMissions: () => request<{ missions: Mission[] }>('/api/missions'),
  getTasks: () => request<{ missions: Mission[]; tasks: LegacyTask[] }>('/api/tasks'),

  // Results
  getResults: () => request<ResultsResponse>('/api/results'),
  previewCsv: (path: string, rows = 20) =>
    request<{ columns: string[]; rows: Record<string, string>[]; total_rows: number }>(
      `/api/results/preview?path=${encodeURIComponent(path)}&rows=${rows}`,
    ),
  downloadCsv: (path: string) => `${getCurrentAppBase()}/api/results/download?path=${encodeURIComponent(path)}`,

  // Accounts
  getAccounts: () => request<AccountsResponse>('/api/accounts'),

  // Inspection Logs
  getInspectLogs: () => request<{ entries: InspectLogEntry[] }>('/api/inspect-logs'),
  getInspectLogContent: (path: string) =>
    request<{ content: string; size: number }>(`/api/inspect-logs/content?path=${encodeURIComponent(path)}`),

  // Scheduler
  getSchedulerStatus: () => request<SchedulerStatus>('/api/scheduler-status'),
  startScheduler: () => request<{ ok: boolean }>('/api/scheduler/start', { method: 'POST' }),
  stopScheduler: () => request<{ ok: boolean }>('/api/scheduler/stop', { method: 'POST' }),

  // Config
  getConfig: () => request<ConfigData>('/api/config'),
  saveConfig: (data: Partial<ConfigData>) =>
    request<{ ok: boolean }>('/api/config', { method: 'PUT', body: JSON.stringify(data) }),

  // Hold (Pause)
  getHoldStatus: (platform?: string) =>
    request<{ holds: Record<string, string> }>(`/api/hold${platform ? `?platform=${encodeURIComponent(platform)}` : ''}`),
  createHold: (platform?: string, reason?: string) =>
    request<{ ok: boolean }>('/api/hold', { method: 'POST', body: JSON.stringify({ platform, reason }) }),
  deleteHold: (platform?: string) =>
    request<{ ok: boolean }>('/api/hold', { method: 'DELETE', body: JSON.stringify({ platform }) }),

  // Browser Profiles (Platform → Account)
  getBrowserProfiles: () => request<{ platforms: BrowserPlatform[] }>('/api/browser-profiles'),
  createBrowserPlatform: (data: { name: string; url: string }) =>
    request<{ ok: boolean; platform: BrowserPlatform }>('/api/browser-profiles/platforms', { method: 'POST', body: JSON.stringify(data) }),
  updateBrowserPlatform: (id: string, data: Partial<Pick<BrowserPlatform, 'name' | 'url'>>) =>
    request<{ ok: boolean; platform: BrowserPlatform }>(`/api/browser-profiles/platforms/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteBrowserPlatform: (id: string) =>
    request<{ ok: boolean }>(`/api/browser-profiles/platforms/${id}`, { method: 'DELETE' }),
  createBrowserAccount: (platformId: string, data: { name: string }) =>
    request<{ ok: boolean; account: BrowserAccount }>(`/api/browser-profiles/platforms/${platformId}/accounts`, { method: 'POST', body: JSON.stringify(data) }),
  updateBrowserAccount: (platformId: string, accountId: string, data: { name?: string }) =>
    request<{ ok: boolean; account: BrowserAccount }>(`/api/browser-profiles/platforms/${platformId}/accounts/${accountId}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteBrowserAccount: (platformId: string, accountId: string) =>
    request<{ ok: boolean }>(`/api/browser-profiles/platforms/${platformId}/accounts/${accountId}`, { method: 'DELETE' }),
  startBrowserAccount: (platformId: string, accountId: string) =>
    request<{ ok: boolean; account: BrowserAccount }>(`/api/browser-profiles/platforms/${platformId}/accounts/${accountId}/start`, { method: 'POST' }),
  stopBrowserAccount: (platformId: string, accountId: string) =>
    request<{ ok: boolean; account: BrowserAccount }>(`/api/browser-profiles/platforms/${platformId}/accounts/${accountId}/stop`, { method: 'POST' }),
};

// ─── Types ─────────────────────────────────────────────────

export interface BeeSummary {
  bee_id: string;
  status: string | null;
  pid: number | null;
  restart_count: number;
  health_issues: string[];
  last_progress: any;
  started_at: string | null;
  finished_at: string | null;
  recovery_log: string[];
}

export interface SubTask {
  subtask_id: string;
  file: string;
  description: string;
  status: string;
  progress: Record<string, any>;
  subtasks: any[];
  output_file: string;
  cookie_path: string;
  bees: BeeSummary[];
  created_at: string;
  updated_at: string;
}

export interface Mission {
  mission_id: string;
  platform: string;
  description: string;
  user_request: string;
  type: 'crawler' | 'automation';
  status: string;
  phases: any[];
  subtasks: SubTask[];
  created_at: string;
  updated_at: string;
}

export interface LegacyTask {
  task_id: string;
  platform: string;
  description: string;
  status: string;
  progress: Record<string, any>;
  subtasks: any[];
  created_at: string;
  updated_at: string;
  bee: BeeSummary | null;
}

export interface ResultsResponse {
  platforms: Record<string, {
    files: {
      name: string;
      path: string;
      size_bytes: number;
      rows: number;
      modified: string;
      type: string;
    }[];
  }>;
}

export interface AccountInfo {
  account: string;
  login_type: string;
  cookie_path: string;
  cookie_exists: boolean;
  status: string;
  last_used: string;
  remark: string;
}

export interface AccountsResponse {
  platforms: Record<string, { accounts: AccountInfo[] }>;
}

export interface InspectLogEntry {
  file: string;
  name: string;
  type: 'inspect' | 'reflect';
  started_at: string;
  finished_at: string;
  exit_code: number | null;
  size_bytes: number;
}

export interface SchedulerStatus {
  running: boolean;
  pid: string | null;
  interval_min: number;
  reflect_mode: 'interval' | 'daily';
  reflect_interval_min: number;
  reflect_time: string;
  last_inspect: string;
  last_reflect: string;
}

export interface BrowserAccount {
  id: string;
  name: string;
  status: 'stopped' | 'running';
  display: number | null;
  vnc_port: number | null;
  cdp_port: number | null;
  pids: Record<string, number | null>;
  created_at: string;
  current_task?: string | null;
  current_task_detail?: { mission_id?: string; mode?: string; task_json?: string } | null;
}

export interface BrowserPlatform {
  id: string;
  name: string;
  url: string;
  accounts: BrowserAccount[];
}

export interface ConfigData {
  claude_bin: string;
  headless_api_key: string;
  headless_api_key_set?: boolean;
  headless_base_url: string;
  headless_model: string;
  browser_visible: boolean;
  inspect_interval_min: number;
  reflect_mode: 'interval' | 'daily';
  reflect_interval_min: number;
  reflect_time: string;
  [key: string]: any;
}
