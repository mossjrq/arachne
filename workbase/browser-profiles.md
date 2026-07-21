# 浏览器 Profile（网站管理）

## 核心概念

Dashboard 侧栏"网站管理"维护着一组**浏览器 Profile**。每个 Profile 对应一个独立的 Playwright 持久化浏览器实例（Xvfb + x11vnc + Chromium），用户可以在里面手动登录网站。浏览器状态（cookie、localStorage）持久保存在 `cookies/<profile_id>/browser_profile/`。

每个运行中的 Profile 暴露一个 **CDP 端口**（Chrome DevTools Protocol），CLI 可以通过它直接连接并操作这个浏览器——用户通过 VNC 能实时看到所有操作。

## 何时使用

**勘察新平台时**，如果用户说"我已经登录了某某网站"，说明该网站在"网站管理"里有已登录的 Profile。此时：

1. **绝对不要**用 `mcp__playwright__browser_navigate` 直接打开网站——那是全新浏览器，没有登录态，会触发验证码
2. **绝对不要**用 `launch_persistent_context` 创建新实例——Chromium 会锁文件冲突
3. **正确做法**：通过 CDP 连接到 Profile 的运行中浏览器

## 操作步骤

### 1. 查看已有 Profile

```bash
curl -s http://localhost:9080/api/browser-profiles | python3 -c "
import sys, json
data = json.load(sys.stdin)
for p in data['profiles']:
    cdp = p.get('cdp_port', '?')
    print(f\"  {p['id']}: {p['name']} | status={p['status']} | cdp={cdp}\")
"
```

输出中 `cdp_port` 是关键——它是浏览器的 CDP 端口号。

### 2. 通过 CDP 连接到 Profile 浏览器（推荐）

这是**唯一正确的方式**。连接后你的所有操作用户都能在 VNC 里实时看到。

```bash
python3 << 'EOF'
from playwright.sync_api import sync_playwright

pw = sync_playwright().start()
browser = pw.chromium.connect_over_cdp("http://localhost:<cdp_port>")

# 获取已有页面或新建
context = browser.contexts[0]
page = context.pages[0] if context.pages else context.new_page()

# 现在可以操作了——所有操作实时显示在 VNC 中
page.goto("https://www.douyin.com")
print(page.title())

# 用完后不要关闭浏览器！只断开连接
browser.close()  # 只断开 CDP 连接，不关闭浏览器本身
pw.stop()
EOF
```

**关键**：`browser.close()` 只断开 CDP 连接，不会关闭用户的浏览器。`context` 拥有完整的登录态，无需额外加载 cookie。

### 3. 拦截 API 请求

连接 CDP 后，可以正常使用 Playwright 的所有功能，包括请求拦截：

```python
# 在 CDP 连接的浏览器中拦截请求
responses = []
def handle_response(resp):
    if "/aweme/" in resp.url and resp.status == 200:
        responses.append({"url": resp.url, "status": resp.status})

page.on("response", handle_response)
page.goto("https://www.douyin.com/user/xxx")
page.wait_for_timeout(5000)

for r in responses:
    print(r["url"])
```

### 4. 如果 Profile 未运行

如果 Profile status=stopped，需要先启动：

```bash
curl -X POST http://localhost:9080/api/browser-profiles/<profile_id>/start
```

启动后等几秒让浏览器加载完成，再通过 CDP 连接。

## 工蜂脚本中使用

**工蜂必须直接连接到 Profile 的 CDP 浏览器实例**，不要导出 cookie 再启动新浏览器。这样所有操作在 VNC 中对用户可见。

```python
from common.browser import connect_cdp, disconnect_cdp, refresh_cdp_page

def main():
    pw = sync_playwright().start()
    browser, context, page = connect_cdp(pw, "http://localhost:9302")

    # context 已拥有完整登录态，直接工作
    page.goto("https://www.douyin.com/user/xxx")
    # ... 爬取逻辑 ...

    # 长时间运行时定期刷新页面释放内存
    page = refresh_cdp_page(context, page)

    # ... 继续工作 ...

    # 用完后断开（不关闭浏览器）
    disconnect_cdp(browser, page)
    pw.stop()
```

**关键**：
- `connect_cdp()` 连接到已有浏览器，`disconnect_cdp()` 只断开连接不关浏览器
- context 拥有完整登录态，无需额外加载 cookie
- **禁止** `playwright.chromium.launch()` 启动新浏览器
- 每个 task JSON 中包含 `cdp_endpoint` 字段，脚本从参数读取

## 注意事项

- **CDP 连接不等于关闭浏览器**：`browser.close()` 只断开连接，用户的浏览器继续运行
- **不要用 `launch_persistent_context` 连接正在运行的 Profile**——文件锁冲突
- Profile 的 `status` 和 `cdp_port` 可通过 API 实时查询
- 每个 Profile 独占一个 Xvfb display + x11vnc 端口 + CDP 端口，资源有限，不用时及时停止
