"""蒲公英账号登录脚本 - 通过CDP连接浏览器执行登录"""
import asyncio
from playwright.async_api import async_playwright

ACCOUNTS = [
    {"name": "hua_shanshan3@2925.com", "cdp_port": 9314},
    {"name": "hua_shanshan4@2925.com", "cdp_port": 9315},
    {"name": "xu_meijia4@2925.com", "cdp_port": 9316},
    {"name": "he_yueyue6@2925.com", "cdp_port": 9317},
    {"name": "zhangguojuan5@2925.com", "cdp_port": 9318},
    {"name": "liao_xianguo7@2925.com", "cdp_port": 9319},
]

PASSWORD = "Cloud12345"

async def login_account(account):
    cdp_url = f"http://127.0.0.1:{account['cdp_port']}"
    name = account['name']
    try:
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(cdp_url)
            context = browser.contexts[0] if browser.contexts else await browser.new_context()
            page = context.pages[0] if context.pages else await context.new_page()

            print(f"\n[{name}] 开始登录...")

            # 导航到蒲公英首页
            await page.goto("https://pgy.xiaohongshu.com/")
            await page.wait_for_timeout(3000)

            # 关闭可能的引导弹窗
            await page.keyboard.press('Escape')
            await page.wait_for_timeout(500)

            # 点击页面上的登录按钮打开登录弹窗
            login_btn = await page.query_selector('.login-btn')
            if login_btn:
                await login_btn.click()
                print(f"  已点击登录按钮，打开弹窗")
                await page.wait_for_timeout(2000)
            else:
                print(f"  ⚠️ 未找到登录按钮")
                await page.screenshot(path=f"/data/arachne/logs/pgy_{name.replace('@','_')}_error.png", full_page=True)
                await browser.close()
                return

            # 在弹窗内点击"账号登录"tab（避免选到页面banner中的按钮）
            account_tab = await page.query_selector('.login-box >> text=账号登录')
            if not account_tab:
                account_tab = await page.query_selector('.css-404bxh')
            if not account_tab:
                account_tab = await page.query_selector('.d-modal-content >> text=账号登录')

            if account_tab:
                await account_tab.click()
                print(f"  已切换到账号登录")
                await page.wait_for_timeout(1500)
            else:
                print(f"  ⚠️ 未找到账号登录tab")

            # 填写邮箱和密码
            email_input = await page.query_selector('input[placeholder="邮箱"]')
            pwd_input = await page.query_selector('input[placeholder="密码"]')

            if email_input and pwd_input:
                await email_input.fill(name)
                await pwd_input.fill(PASSWORD)
                print(f"  已填写账号密码")

                # 点击登录提交按钮
                submit = await page.query_selector('.beer-login-btn')
                if submit:
                    await submit.click()
                    print(f"  已点击登录，等待响应...")
                    await page.wait_for_timeout(5000)

                # 检查登录结果
                current_url = page.url
                if "/solar/pre-trade/home" in current_url or "/website-login" not in current_url:
                    print(f"  ✅ 登录成功 ({current_url})")
                else:
                    print(f"  ⚠️ 可能登录失败，当前URL: {current_url}")

                # 截图查看结果
                screenshot = f"/data/arachne/logs/pgy_{name.replace('@','_')}_result.png"
                await page.screenshot(path=screenshot, full_page=False)
                print(f"  截图保存: {screenshot}")
            else:
                print(f"  ⚠️ 未找到登录表单")
                await page.screenshot(path=f"/data/arachne/logs/pgy_{name.replace('@','_')}_error.png", full_page=True)

            await browser.close()
    except Exception as e:
        print(f"  ❌ 错误: {e}")

async def main():
    for account in ACCOUNTS:
        await login_account(account)
        await asyncio.sleep(3)

if __name__ == "__main__":
    asyncio.run(main())
