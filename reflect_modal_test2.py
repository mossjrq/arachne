#!/usr/bin/env python3
"""
自省学习 - 直接访问新详情页URL测试弹窗
"""
import asyncio
import json
from datetime import datetime
from playwright.async_api import async_playwright

CDP_URL = "http://127.0.0.1:9326"
RESULTS = []

def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")
    RESULTS.append({"time": ts, "msg": msg})

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(CDP_URL)
        context = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = context.pages[0] if context.pages else await context.new_page()
        await page.bring_to_front()

        # 使用一个历史UID直接访问详情页
        # 这个UID来自之前的知识库样本
        test_uids = [
            "5fe0093e0000000001007108",  # 之前测试过的
            "5fe0136d000000000100ae97",  # 当前页面
            "5d8bff0a0000000001005c74",  # 历史样本
        ]

        for uid in test_uids:
            log(f"=== 测试详情页: {uid} ===")
            try:
                await page.goto(f"https://pgy.xiaohongshu.com/solar/pre-trade/blogger-detail/{uid}",
                               wait_until="domcontentloaded", timeout=20000)
            except:
                pass
            await asyncio.sleep(4)

            log(f"当前URL: {page.url}")
            await page.screenshot(path=f"/data/arachne/logs/reflect/2026-04-28_reflect_detail_{uid[-6:]}.png", full_page=True)

            # 检查弹窗
            modal = await page.query_selector(".d-modal-mask")
            modal_exists = bool(modal)
            log(f"弹窗存在: {modal_exists}")

            if modal_exists:
                try:
                    modal_body = await modal.query_selector(".d-modal-body, .d-modal-content, .d-modal")
                    modal_text = await modal_body.inner_text() if modal_body else ""
                    log(f"弹窗内容: {modal_text[:150]}")
                except Exception as e:
                    log(f"获取弹窗内容出错: {e}")

                # 测试关闭方案
                # 1. X按钮
                close_btn = await modal.query_selector(".d-modal-close, .close-icon, [class*=close], .icon-close")
                if close_btn:
                    log("尝试点击X按钮")
                    try:
                        await close_btn.click()
                        await asyncio.sleep(1)
                        log(f"点击X后弹窗存在: {bool(await page.query_selector('.d-modal-mask'))}")
                    except Exception as e:
                        log(f"点击X出错: {e}")

                # 2. Escape
                if await page.query_selector(".d-modal-mask"):
                    log("尝试按Escape")
                    await page.keyboard.press("Escape")
                    await asyncio.sleep(1)
                    log(f"Escape后弹窗存在: {bool(await page.query_selector('.d-modal-mask'))}")

                # 3. JS移除mask
                if await page.query_selector(".d-modal-mask"):
                    log("尝试JS移除d-modal-mask")
                    await page.evaluate("() => { document.querySelectorAll('.d-modal-mask').forEach(m => m.remove()); }")
                    await asyncio.sleep(0.5)
                    log(f"JS移除mask后弹窗存在: {bool(await page.query_selector('.d-modal-mask'))}")

                # 4. JS移除所有modal元素
                if await page.query_selector(".d-modal-mask"):
                    log("尝试JS移除所有modal相关元素")
                    await page.evaluate("""() => {
                        document.querySelectorAll('.d-modal-mask, .d-modal, [class*="modal"]').forEach(m => m.remove());
                    }""")
                    await asyncio.sleep(0.5)
                    log(f"JS移除所有modal后弹窗存在: {bool(await page.query_selector('.d-modal-mask'))}")
            else:
                log("该详情页无弹窗")

            # 记录状态
            page_text = await page.inner_text("body")
            import re
            match = re.search(r'数据更新至[：:]\s*(\d{4}-\d{2}-\d{2})', page_text)
            if match:
                log(f"数据更新日期: {match.group(1)}")

            if "数据概览" in page_text and "笔记数据" in page_text:
                status = "A-完整"
            elif "暂未入驻" in page_text:
                status = "B-暂未入驻"
            elif "账号注销" in page_text:
                status = "C-重度受限"
            else:
                status = "其他/需进一步判断"
            log(f"详情页状态: {status}")
            log("---")

        # 保存结果
        with open("/data/arachne/logs/reflect/2026-04-28_reflect_modal2_results.json", "w") as f:
            json.dump(RESULTS, f, ensure_ascii=False, indent=2)

        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
