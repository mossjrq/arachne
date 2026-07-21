#!/usr/bin/env python3
"""
自省学习 - 测试新详情页是否有弹窗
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

        log("=== 访问列表页找新博主测试弹窗 ===")
        try:
            await page.goto("https://pgy.xiaohongshu.com/solar/pre-trade/note/kol", wait_until="domcontentloaded", timeout=20000)
        except:
            pass
        await asyncio.sleep(3)

        # 关闭可能的弹窗
        await page.evaluate("() => { document.querySelectorAll('.d-modal-mask').forEach(m => m.remove()); }")
        await asyncio.sleep(0.5)

        # 点击第二个博主卡片进入新详情页
        cards = await page.query_selector_all(".kol-card-container")
        log(f"列表页卡片数量: {len(cards)}")

        if len(cards) >= 2:
            second_card = cards[1]
            name_el = await second_card.query_selector(".distributor-name")
            name = await name_el.inner_text() if name_el else "unknown"
            log(f"点击第二个博主: {name}")

            # 先截图列表页
            await page.screenshot(path="/data/arachne/logs/reflect/2026-04-28_reflect_list_for_modal.png", full_page=True)

            # 滚动到元素可见再点击
            await name_el.scroll_into_view_if_needed()
            await asyncio.sleep(0.5)
            await name_el.click()
            await asyncio.sleep(4)

            log(f"详情页 URL: {page.url}")
            await page.screenshot(path="/data/arachne/logs/reflect/2026-04-28_reflect_new_detail.png", full_page=True)

            # 检查弹窗
            modal = await page.query_selector(".d-modal-mask")
            modal_exists = bool(modal)
            log(f"新详情页弹窗存在: {modal_exists}")

            if modal_exists:
                try:
                    modal_body = await modal.query_selector(".d-modal-body, .d-modal-content")
                    modal_text = await modal_body.inner_text() if modal_body else ""
                    log(f"弹窗内容: {modal_text[:150]}")
                except:
                    pass

                # 测试关闭方案
                # 1. X按钮
                close_btn = await modal.query_selector(".d-modal-close, .close-icon, [class*=close]")
                if close_btn:
                    log("尝试点击X按钮")
                    await close_btn.click()
                    await asyncio.sleep(1)
                    log(f"点击X后弹窗存在: {bool(await page.query_selector('.d-modal-mask'))}")

                # 2. Escape
                if await page.query_selector(".d-modal-mask"):
                    log("尝试按Escape")
                    await page.keyboard.press("Escape")
                    await asyncio.sleep(1)
                    log(f"Escape后弹窗存在: {bool(await page.query_selector('.d-modal-mask'))}")

                # 3. JS移除
                if await page.query_selector(".d-modal-mask"):
                    log("尝试JS移除")
                    await page.evaluate("() => { document.querySelectorAll('.d-modal-mask, .d-modal').forEach(m => m.remove()); }")
                    await asyncio.sleep(0.5)
                    log(f"JS移除后弹窗存在: {bool(await page.query_selector('.d-modal-mask'))}")
            else:
                log("新详情页也无弹窗")

            # 记录详情页状态
            page_text = await page.inner_text("body")
            if "数据概览" in page_text and "笔记数据" in page_text:
                status = "A-完整"
            elif "暂未入驻" in page_text:
                status = "B-暂未入驻"
            elif "账号注销" in page_text:
                status = "C-重度受限"
            else:
                status = "其他"
            log(f"新详情页状态: {status}")

            # 检查数据更新日期
            import re
            match = re.search(r'数据更新至[：:]\s*(\d{4}-\d{2}-\d{2})', page_text)
            if match:
                log(f"数据更新日期: {match.group(1)}")
        else:
            log("卡片数量不足")

        # 保存结果
        with open("/data/arachne/logs/reflect/2026-04-28_reflect_modal_results.json", "w") as f:
            json.dump(RESULTS, f, ensure_ascii=False, indent=2)

        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
