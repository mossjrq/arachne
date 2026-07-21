"""检测所有浏览器账号的登录状态"""
import asyncio
import json
from pathlib import Path
from playwright.async_api import async_playwright

HIVE_PATH = Path('/data/arachne/data/hive.json')

async def check_browser_login(cdp_port, platform):
    """通过CDP检测浏览器登录状态"""
    cdp_url = f"http://127.0.0.1:{cdp_port}"
    try:
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(cdp_url)
            context = browser.contexts[0] if browser.contexts else await browser.new_context()
            page = context.pages[0] if context.pages else await context.new_page()

            url = page.url
            login_status = 'unknown'

            if 'pgy.xiaohongshu.com' in url:
                # 蒲公英：检查是否有登录弹窗或登录按钮
                login_btn = await page.query_selector('text=登录, text=登入')
                login_modal = await page.query_selector('[class*="login"]')
                # 检查是否有用户信息
                user_info = await page.query_selector('[class*="user"], [class*="avatar"]')
                if user_info:
                    login_status = 'logged_in'
                elif login_btn or login_modal:
                    login_status = 'expired'
                else:
                    # 截图进一步判断
                    login_status = 'unknown'

            elif 'douyin.com' in url:
                # 抖音：检查是否有用户头像或登录按钮
                avatar = await page.query_selector('img[class*="avatar"], [class*="user-avatar"]')
                login_btn = await page.query_selector('text=登录')
                if avatar:
                    login_status = 'logged_in'
                elif login_btn:
                    login_status = 'expired'

            elif 'taobao.com' in url:
                # 淘宝：检查登录状态
                user_info = await page.query_selector('[class*="site-nav-user"]')
                login_btn = await page.query_selector('text=请登录')
                if user_info:
                    login_status = 'logged_in'
                elif login_btn:
                    login_status = 'expired'

            elif 'goofish.com' in url:
                # 咸鱼
                user_info = await page.query_selector('[class*="user"]')
                login_btn = await page.query_selector('text=登录')
                if user_info:
                    login_status = 'logged_in'
                elif login_btn:
                    login_status = 'expired'

            elif 'dianping.com' in url:
                # 大众点评
                user_info = await page.query_selector('[class*="user"]')
                login_btn = await page.query_selector('text=登录')
                if user_info:
                    login_status = 'logged_in'
                elif login_btn:
                    login_status = 'expired'

            await browser.close()
            return login_status, url
    except Exception as e:
        return f'error: {e}', ''

async def main():
    hive = json.loads(HIVE_PATH.read_text())

    for bee_id, bee in hive.get('bees', {}).items():
        cdp_port = bee.get('cdp_port')
        if not cdp_port:
            continue
        if bee.get('browser_status') != 'running':
            continue

        platform = bee.get('platform', '')
        login_status, url = await check_browser_login(cdp_port, platform)
        bee['login_status'] = login_status
        bee['last_url'] = url
        bee['last_check_at'] = __import__('datetime').datetime.now().isoformat()

        print(f"{bee.get('account_name', bee_id)} ({bee.get('platform_name', platform)}): login={login_status}, url={url[:60]}")

    HIVE_PATH.write_text(json.dumps(hive, ensure_ascii=False, indent=2))
    print("\n已更新 hive.json")

if __name__ == '__main__':
    asyncio.run(main())
