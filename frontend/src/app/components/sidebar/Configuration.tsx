import { useEffect, useState } from 'react';
import { Eye, EyeOff, Save, Loader2, Clock, Calendar } from 'lucide-react';
import { toast } from 'sonner';
import { api, type ConfigData } from '../../api';

export default function Configuration() {
  const [config, setConfig] = useState<Partial<ConfigData>>({ browser_visible: false });
  const [headlessApiKey, setHeadlessApiKey] = useState('');
  const [maskedHeadlessApiKey, setMaskedHeadlessApiKey] = useState('');
  const [headlessApiKeySet, setHeadlessApiKeySet] = useState(false);
  const [showApiKey, setShowApiKey] = useState(false);
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(true);

  const loadConfig = async () => {
    setLoading(true);
    try {
      const data = await api.getConfig();
      setConfig({
        claude_bin: data.claude_bin || '',
        headless_base_url: data.headless_base_url || '',
        headless_model: data.headless_model || '',
        browser_visible: Boolean(data.browser_visible),
        inspect_interval_min: typeof data.inspect_interval_min === 'number' ? data.inspect_interval_min : 10,
        reflect_mode: data.reflect_mode || 'daily',
        reflect_interval_min: typeof data.reflect_interval_min === 'number' ? data.reflect_interval_min : 60,
        reflect_time: data.reflect_time || '00:10',
      });
      setHeadlessApiKey('');
      setMaskedHeadlessApiKey(data.headless_api_key_set ? (data.headless_api_key || '') : '');
      setHeadlessApiKeySet(Boolean(data.headless_api_key_set));
    } catch (error: any) {
      toast.error(error.message || '加载配置失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadConfig();
  }, []);

  const handleSave = async () => {
    setSaving(true);
    try {
      const payload: Partial<ConfigData> = {
        headless_base_url: (config.headless_base_url || '').trim(),
        headless_model: (config.headless_model || '').trim(),
        browser_visible: Boolean(config.browser_visible),
        inspect_interval_min: Math.max(1, config.inspect_interval_min ?? 10),
        reflect_mode: config.reflect_mode || 'daily',
        reflect_interval_min: Math.max(1, config.reflect_interval_min ?? 60),
        reflect_time: (config.reflect_time || '00:10').trim(),
      };

      if (headlessApiKey.trim()) {
        payload.headless_api_key = headlessApiKey.trim();
      }

      await api.saveConfig(payload);
      toast.success('配置已保存');
      await loadConfig();
    } catch (error: any) {
      toast.error(error.message || '保存失败');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return <div className="p-4 text-sm text-gray-500">加载中...</div>;
  }

  return (
    <div className="p-4 space-y-5">
      <div className="space-y-3">
        <div className="flex items-center gap-2 pb-2 border-b border-gray-700">
          <div className="w-1 h-4 bg-gradient-to-b from-purple-500 to-pink-500 rounded-full shadow-lg shadow-purple-500/50" />
          <h3 className="text-sm font-semibold text-gray-300">
            无头调用 API 配置
          </h3>
        </div>

        <div className="group">
          <label className="block text-xs text-gray-400 mb-2 group-focus-within:text-purple-400 transition-colors">
            Base URL
          </label>
          <div className="relative">
            <input
              type="text"
              value={config.headless_base_url || ''}
              onChange={(e) => setConfig({ ...config, headless_base_url: e.target.value })}
              className="w-full px-3 py-2 bg-gray-800/50 border border-gray-700 rounded text-sm text-gray-200 focus:outline-none focus:border-purple-500 focus:shadow-lg focus:shadow-purple-500/20 transition-all"
              placeholder="https://api.openai.com/v1"
            />
            <div className="absolute inset-0 rounded pointer-events-none opacity-0 group-focus-within:opacity-100 transition-opacity bg-gradient-to-r from-purple-500/5 via-pink-500/5 to-purple-500/5" />
          </div>
        </div>

        <div className="group">
          <label className="block text-xs text-gray-400 mb-2 group-focus-within:text-purple-400 transition-colors">
            模型名称
          </label>
          <div className="relative">
            <input
              type="text"
              value={config.headless_model || ''}
              onChange={(e) => setConfig({ ...config, headless_model: e.target.value })}
              className="w-full px-3 py-2 bg-gray-800/50 border border-gray-700 rounded text-sm text-gray-200 focus:outline-none focus:border-purple-500 focus:shadow-lg focus:shadow-purple-500/20 transition-all"
              placeholder="claude-sonnet-4-5"
            />
            <div className="absolute inset-0 rounded pointer-events-none opacity-0 group-focus-within:opacity-100 transition-opacity bg-gradient-to-r from-purple-500/5 via-pink-500/5 to-purple-500/5" />
          </div>
        </div>

        <div className="group">
          <label className="block text-xs text-gray-400 mb-2 group-focus-within:text-purple-400 transition-colors">
            API Key
          </label>
          <div className="relative">
            <div className="relative">
              <input
                type={showApiKey ? 'text' : 'password'}
                value={headlessApiKey}
                onChange={(e) => setHeadlessApiKey(e.target.value)}
                className="w-full px-3 py-2 pr-10 bg-gray-800/50 border border-gray-700 rounded text-sm text-gray-200 focus:outline-none focus:border-purple-500 focus:shadow-lg focus:shadow-purple-500/20 transition-all font-mono"
                placeholder={maskedHeadlessApiKey || 'sk-...'}
              />
              <div className="absolute inset-0 rounded pointer-events-none opacity-0 focus-within:opacity-100 transition-opacity bg-gradient-to-r from-purple-500/5 via-pink-500/5 to-purple-500/5" />
            </div>
            <button
              onClick={() => setShowApiKey(!showApiKey)}
              className="absolute right-2 top-1/2 -translate-y-1/2 p-1.5 text-gray-400 hover:text-gray-300 transition-colors"
            >
              {showApiKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
            </button>
          </div>
          <div className={`text-xs mt-1 ${headlessApiKeySet ? 'text-green-500' : 'text-yellow-500'}`}>
            {headlessApiKeySet ? 'Key 已设置，填新值可替换' : '未配置'}
          </div>
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex items-center gap-2 pb-2 border-b border-gray-700">
          <div className="w-1 h-4 bg-gradient-to-b from-orange-500 to-yellow-500 rounded-full shadow-lg shadow-orange-500/50" />
          <h3 className="text-sm font-semibold text-gray-300">
            调度频率
          </h3>
        </div>

        <div className="group">
          <label className="block text-xs text-gray-400 mb-2 group-focus-within:text-orange-400 transition-colors">
            巡检间隔（分钟）
          </label>
          <div className="relative">
            <input
              type="number"
              min={1}
              max={1440}
              value={config.inspect_interval_min ?? 10}
              onChange={(e) => {
                const v = parseInt(e.target.value, 10);
                setConfig({ ...config, inspect_interval_min: isNaN(v) ? 10 : Math.max(1, v) });
              }}
              className="w-full px-3 py-2 bg-gray-800/50 border border-gray-700 rounded text-sm text-gray-200 focus:outline-none focus:border-orange-500 focus:shadow-lg focus:shadow-orange-500/20 transition-all"
            />
            <div className="absolute inset-0 rounded pointer-events-none opacity-0 group-focus-within:opacity-100 transition-opacity bg-gradient-to-r from-orange-500/5 via-yellow-500/5 to-orange-500/5" />
          </div>
          <div className="text-xs text-gray-500 mt-1">
            巡检脚本的运行间隔，重启 scheduler 后生效
          </div>
        </div>

        <div className="space-y-2">
          <label className="block text-xs text-gray-400 transition-colors">
            自省模式
          </label>
          <div className="flex gap-2">
            <button
              onClick={() => setConfig({ ...config, reflect_mode: 'interval' })}
              className={`flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded text-xs font-medium transition-all border ${
                config.reflect_mode === 'interval'
                  ? 'bg-orange-500/20 border-orange-500/50 text-orange-300'
                  : 'bg-gray-800/50 border-gray-700 text-gray-400 hover:text-gray-300'
              }`}
            >
              <Clock className="w-3.5 h-3.5" />
              按间隔
            </button>
            <button
              onClick={() => setConfig({ ...config, reflect_mode: 'daily' })}
              className={`flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded text-xs font-medium transition-all border ${
                config.reflect_mode === 'daily'
                  ? 'bg-orange-500/20 border-orange-500/50 text-orange-300'
                  : 'bg-gray-800/50 border-gray-700 text-gray-400 hover:text-gray-300'
              }`}
            >
              <Calendar className="w-3.5 h-3.5" />
              每日固定
            </button>
          </div>
        </div>

        {config.reflect_mode === 'interval' ? (
          <div className="group">
            <label className="block text-xs text-gray-400 mb-2 group-focus-within:text-orange-400 transition-colors">
              自省间隔（分钟）
            </label>
            <div className="relative">
              <input
                type="number"
                min={1}
                max={10080}
                value={config.reflect_interval_min ?? 60}
                onChange={(e) => {
                  const v = parseInt(e.target.value, 10);
                  setConfig({ ...config, reflect_interval_min: isNaN(v) ? 60 : Math.max(1, v) });
                }}
                className="w-full px-3 py-2 bg-gray-800/50 border border-gray-700 rounded text-sm text-gray-200 focus:outline-none focus:border-orange-500 focus:shadow-lg focus:shadow-orange-500/20 transition-all"
              />
              <div className="absolute inset-0 rounded pointer-events-none opacity-0 group-focus-within:opacity-100 transition-opacity bg-gradient-to-r from-orange-500/5 via-yellow-500/5 to-orange-500/5" />
            </div>
            <div className="text-xs text-gray-500 mt-1">
              每 N 分钟触发一次自省，scheduler 运行中修改后下次循环生效
            </div>
          </div>
        ) : (
          <div className="group">
            <label className="block text-xs text-gray-400 mb-2 group-focus-within:text-orange-400 transition-colors">
              自省时间（HH:MM）
            </label>
            <div className="relative">
              <input
                type="text"
                value={config.reflect_time || '00:10'}
                onChange={(e) => setConfig({ ...config, reflect_time: e.target.value })}
                pattern="[0-9]{2}:[0-9]{2}"
                className="w-full px-3 py-2 bg-gray-800/50 border border-gray-700 rounded text-sm text-gray-200 focus:outline-none focus:border-orange-500 focus:shadow-lg focus:shadow-orange-500/20 transition-all font-mono"
                placeholder="00:10"
              />
              <div className="absolute inset-0 rounded pointer-events-none opacity-0 group-focus-within:opacity-100 transition-opacity bg-gradient-to-r from-orange-500/5 via-yellow-500/5 to-orange-500/5" />
            </div>
            <div className="text-xs text-gray-500 mt-1">
              每天固定时间点触发一次自省，scheduler 运行中修改后下次循环生效
            </div>
          </div>
        )}
      </div>

      <div className="space-y-3">
        <div className="flex items-center gap-2 pb-2 border-b border-gray-700">
          <div className="w-1 h-4 bg-gradient-to-b from-blue-500 to-cyan-500 rounded-full shadow-lg shadow-blue-500/50" />
          <h3 className="text-sm font-semibold text-gray-300">
            浏览器可视化
          </h3>
        </div>

        <div className="flex items-center justify-between p-3 bg-gradient-to-br from-gray-800/30 to-gray-900/20 rounded-lg border border-gray-700/50 hover:border-gray-600/50 transition-all group relative overflow-hidden">
          <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/0 group-hover:via-white/5 to-transparent transition-all pointer-events-none" />
          <div className="relative z-10">
            <div className="text-sm text-gray-200 mb-0.5 font-medium">
              显示浏览器窗口
            </div>
            <div className="text-xs text-gray-500">
              开启后可在浏览器视图中查看实时操作
            </div>
          </div>

          <button
            onClick={() => setConfig({ ...config, browser_visible: !config.browser_visible })}
            className={`relative w-14 h-7 rounded-full transition-all shadow-inner z-10 shrink-0 ${
              config.browser_visible
                ? 'bg-gradient-to-r from-purple-500 to-pink-500 shadow-lg shadow-purple-500/30 border border-purple-500/50'
                : 'bg-gray-600 border border-gray-700'
            }`}
          >
            <div className={`absolute top-0.5 w-6 h-6 bg-white rounded-full transition-all shadow-md ${
              config.browser_visible ? 'left-7' : 'left-0.5'
            }`} />
          </button>
        </div>
      </div>

      <button
        onClick={() => void handleSave()}
        disabled={saving}
        className="w-full px-4 py-2.5 bg-gradient-to-r from-purple-500 to-pink-500 hover:from-purple-600 hover:to-pink-600 disabled:from-gray-700 disabled:to-gray-700 disabled:text-gray-500 text-white rounded-lg transition-all flex items-center justify-center gap-2 text-sm font-medium shadow-lg hover:shadow-purple-500/30 hover:scale-[1.02] active:scale-95 relative group overflow-hidden"
      >
        <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/20 to-transparent opacity-0 group-hover:opacity-100 group-hover:animate-[shimmer_1.5s_infinite] pointer-events-none" />
        {saving ? <Loader2 className="w-4 h-4 relative z-10 animate-spin" /> : <Save className="w-4 h-4 relative z-10" />}
        <span className="relative z-10">{saving ? '保存中...' : '保存配置'}</span>
      </button>

      <div className="p-3 bg-gradient-to-br from-blue-500/10 via-cyan-500/10 to-blue-500/10 bg-[length:200%_200%] border border-blue-500/30 rounded-lg relative overflow-hidden group shadow-lg shadow-blue-500/10">
        <div className="absolute inset-0 bg-gradient-to-r from-transparent via-blue-500/10 to-transparent opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none" />
        <div className="absolute top-0 right-0 w-16 h-16 bg-blue-500/10 rounded-full blur-2xl" />
        <div className="text-xs text-blue-300 flex items-start gap-2 relative z-10">
          <div className="w-1.5 h-1.5 mt-1.5 bg-blue-400 rounded-full animate-pulse shadow-lg shadow-blue-400/50 shrink-0" />
          <div>配置将应用于调度器自动任务和 Web 对话功能</div>
        </div>
      </div>
    </div>
  );
}
