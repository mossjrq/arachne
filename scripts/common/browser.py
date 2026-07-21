"""
Playwright 浏览器管理模块
- CDP 连接到已有浏览器实例（工蜂模式，所有操作对用户可见）
- 反检测（stealth）：隐藏自动化指纹
- 保存 cookie
- 检查登录状态
- 定期刷新页面防内存泄漏
"""
import json
import os
from playwright.sync_api import sync_playwright, Browser, BrowserContext, Page
from playwright_stealth import Stealth

_stealth = Stealth()


def _apply_stealth(page: Page):
    """对 page 应用反检测补丁。"""
    _stealth.apply_stealth_sync(page)


def connect_cdp(
    playwright: sync_playwright,
    cdp_endpoint: str,
) -> tuple[Browser, BrowserContext, Page]:
    """通过 CDP 连接到已有浏览器实例。

    工蜂必须使用此方法，不得自行启动浏览器。
    所有操作在 VNC 中对用户可见。

    Args:
        cdp_endpoint: CDP 地址，如 "http://localhost:9302"

    Returns:
        (browser, context, page) 元组。context 拥有完整的登录态。
    """
    browser = playwright.chromium.connect_over_cdp(cdp_endpoint)

    if browser.contexts:
        context = browser.contexts[0]
    else:
        context = browser.new_context()

    page = context.new_page()
    _apply_stealth(page)
    page.set_default_timeout(30000)
    return browser, context, page


def disconnect_cdp(browser: Browser, page: Page = None):
    """断开 CDP 连接，关闭工蜂创建的页面，不影响浏览器本身。

    browser.close() 只断开 CDP 连接，用户的浏览器继续运行。
    """
    if page:
        try:
            page.close()
        except Exception:
            pass
    try:
        browser.close()  # 只断开连接，不关闭浏览器
    except Exception:
        pass


def refresh_cdp_page(context: BrowserContext, old_page: Page) -> Page:
    """在 CDP 连接中刷新页面（关闭旧页面，创建新页面）。

    长时间运行时 Chromium 内存会逐渐膨胀，定期刷新页面可释放。
    注意：CDP 模式下不能关闭 context（那是用户的浏览器），只能刷新页面。
    """
    old_page.close()
    page = context.new_page()
    _apply_stealth(page)
    page.set_default_timeout(30000)
    return page


def _parse_proxy(proxy_url: str) -> dict:
    """解析代理 URL 为 Playwright proxy dict。"""
    from urllib.parse import urlparse
    parsed = urlparse(proxy_url)
    proxy_opts = {"server": f"{parsed.scheme}://{parsed.hostname}:{parsed.port}"}
    if parsed.username:
        proxy_opts["username"] = parsed.username
    if parsed.password:
        proxy_opts["password"] = parsed.password
    return proxy_opts


def create_context(
    playwright: sync_playwright,
    cookie_path: str,
    headless: bool = True,
    proxy: str = None,
) -> tuple[Browser, BrowserContext, Page]:
    """[已废弃] 启动新浏览器。工蜂应使用 connect_cdp()。此函数仅作向后兼容保留。"""
    launch_opts = {
        "headless": headless,
        "args": [
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-blink-features=AutomationControlled",
        ],
    }
    if proxy:
        launch_opts["proxy"] = _parse_proxy(proxy)

    browser = playwright.chromium.launch(**launch_opts)

    if os.path.exists(cookie_path):
        with open(cookie_path, "r", encoding="utf-8") as f:
            storage_state = json.load(f)
        context = browser.new_context(
            storage_state=storage_state,
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        )
    else:
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        )

    page = context.new_page()
    _apply_stealth(page)
    page.set_default_timeout(30000)
    return browser, context, page


def refresh_context(
    browser: Browser,
    cookie_path: str,
    old_context: BrowserContext,
) -> tuple[BrowserContext, Page]:
    """[已废弃] CDP 模式下应使用 refresh_cdp_page() 代替。"""
    old_context.close()
    if os.path.exists(cookie_path):
        with open(cookie_path, "r", encoding="utf-8") as f:
            storage_state = json.load(f)
        context = browser.new_context(
            storage_state=storage_state,
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        )
    else:
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        )
    page = context.new_page()
    _apply_stealth(page)
    page.set_default_timeout(30000)
    return context, page


def save_cookies(context: BrowserContext, cookie_path: str) -> None:
    """保存当前上下文的 cookie 到文件。"""
    os.makedirs(os.path.dirname(cookie_path), exist_ok=True)
    storage_state = context.storage_state()
    with open(cookie_path, "w", encoding="utf-8") as f:
        json.dump(storage_state, f, ensure_ascii=False, indent=2)


def check_login(page: Page, check_url: str = None, check_fn=None) -> bool:
    """检查是否处于登录状态。

    Args:
        page: Playwright Page 对象
        check_url: 可选，检查此 URL 返回的 API 是否成功
        check_fn: 可选，自定义检查函数 (page) -> bool
    """
    if check_fn:
        return check_fn(page)

    if check_url:
        resp = page.evaluate(f"""async () => {{
            const res = await fetch('{check_url}');
            const data = await res.json();
            return JSON.stringify({{ code: data.code, success: data.success }});
        }}""")
        result = json.loads(resp)
        return result.get("success", False) is True

    return False
