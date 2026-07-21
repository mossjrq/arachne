"""检查蒲公英浏览器登录状态并尝试登录"""
import asyncio
import json
from playwright.async_api import async_playwright

ACCOUNTS = [
    {"name": "hua_shanshan3@2925.com", "cdp_port": 9314, "display": 120},
    {"name": "hua_shanshan4@2925.com", "cdp_port": 9315, "display": 121},
    {"name": "xu_meijia4@2925.com", "cdp_port": 9316, "display": 122},
    {"name": "he_yueyue6@2925.com", "cdp_port": 9317, "display": 123},
    {"name": "zhangguojuan5@2925.com", "cdp_port": 9318, "display": 124},
    {"name": "liao_xianguo7@2925.com", "cdp_port": 9319, "display": 125},
]

PASSWORD = "Cloud12345"

async def check_and_login(account):
    cdp_url = f"http://127.0.0.1:{account['cdp_port']}"
    try:
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(cdp_url)
            context = browser.contexts[0] if browser.contexts else await browser.new_context()
            page = context.pages[0] if context.pages else await context.new_page()

            print(f"\n[{account['name']}] 当前页面: {page.url}")

            # 检查是否已登录（查找用户信息元素）
            # 蒲公英登录后通常有用户信息或工作台入口
            await page.wait_for_timeout(2000)

            # 截图查看状态
            screenshot_path = f"/data/arachne/logs/pgy_{account['name'].replace('@','_')}_status.png"
            await page.screenshot(path=screenshot_path, full_page=False)
            print(f"  截图保存: {screenshot_path}")

            # 检查登录状态 - 蒲公英未登录时通常会重定向到登录页或显示登录按钮
            # 尝试查找登录相关的元素
            login_btn = await page.query_selector('text=登录')
            login_btn2 = await page.query_selector('text=登入')
            login_btn3 = await page.query_selector('.login-btn')

            if login_btn or login_btn2 or login_btn3:
                print(f"  状态: 未登录，尝试登录...")
                # 蒲公英登录流程
                # 先导航到登录页确保我们在正确的页面
                await page.goto("https://pgy.xiaohongshu.com/")
                await page.wait_for_timeout(3000)

                # 查找并点击登录按钮
                for selector in ['text=登录', 'text=登入', '.login-btn', '[class*="login"]']:
                    btn = await page.query_selector(selector)
                    if btn:
                        await btn.click()
                        await page.wait_for_timeout(2000)
                        break

                # 填写账号密码
                # 小红书/蒲公英通常有手机号/邮箱输入框
                await page.wait_for_timeout(2000)

                # 尝试多种可能的选择器
                email_selectors = [
                    'input[placeholder*="邮箱"]',
                    'input[placeholder*="手机"]',
                    'input[placeholder*="账号"]',
                    'input[type="text"]',
                    'input[name="email"]',
                    'input[name="account"]',
                ]

                pwd_selectors = [
                    'input[placeholder*="密码"]',
                    'input[type="password"]',
                    'input[name="password"]',
                ]

                email_input = None
                for sel in email_selectors:
                    email_input = await page.query_selector(sel)
                    if email_input:
                        break

                pwd_input = None
                for sel in pwd_selectors:
                    pwd_input = await page.query_selector(sel)
                    if pwd_input:
                        break

                if email_input and pwd_input:
                    await email_input.fill(account['name'])
                    await pwd_input.fill(PASSWORD)
                    print(f"  已填写账号密码")

                    # 查找提交按钮
                    submit_selectors = [
                        'button[type="submit"]',
                        'text=登录',
                        'text=登入',
                        '.submit-btn',
                        'button:has-text("登录")',
                    ]
                    for sel in submit_selectors:
                        submit = await page.query_selector(sel)
                        if submit:
                            await submit.click()
                            print(f"  已点击登录")
                            await page.wait_for_timeout(5000)
                            break

                    # 登录后截图
                    await page.screenshot(path=f"/data/arachne/logs/pgy_{account['name'].replace('@','_')}_after_login.png", full_page=False)
                else:
                    print(f"  警告: 未找到登录表单元素")
                    # 截图看看到底是什么页面
                    await page.screenshot(path=f"/data/arachne/logs/pgy_{account['name'].replace('@','_')}_no_form.png", full_page=True)
            else:
                print(f"  状态: 可能已登录（未找到登录按钮）")

            await browser.close()
    except Exception as e:
        print(f"  错误: {e}")

async def main():
    for account in ACCOUNTS:
        await check_and_login(account)

if __name__ == "__main__":
    asyncio.run(main())
