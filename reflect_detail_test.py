#!/usr/bin/env python3
"""
自省学习脚本 - 详情页专项测试：新客弹窗 + 收藏功能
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
        pages = context.pages

        # 找到 blogger-detail 页面（非 live-blogger-detail）
        target_page = None
        for pg in pages:
            if "blogger-detail" in pg.url and "live-blogger-detail" not in pg.url:
                target_page = pg
                break
        # 如果没有找到，用第一个页面
        page = target_page if target_page else pages[0]
        await page.bring_to_front()

        log(f"=== 详情页弹窗与收藏测试 ===")
        log(f"当前页面 URL: {page.url}")
        await page.screenshot(path="/data/arachne/logs/reflect/2026-04-28_reflect_detail_start.png", full_page=True)

        # 等待页面完全加载
        await asyncio.sleep(3)

        # 检查弹窗
        modal = await page.query_selector(".d-modal-mask")
        modal_exists = bool(modal)
        log(f"弹窗存在: {modal_exists}")

        if modal_exists:
            # 获取弹窗内容
            modal_text = ""
            try:
                modal_body = await modal.query_selector(".d-modal-body, .d-modal-content, .d-modal")
                if modal_body:
                    modal_text = await modal_body.inner_text()
            except:
                pass
            log(f"弹窗内容片段: {modal_text[:120]}")

            # 测试方法1: 找X按钮
            close_btn = await modal.query_selector(".d-modal-close, .close-icon, [class*=close], .icon-close")
            if close_btn:
                log("方法1: 找到X按钮，尝试点击")
                await close_btn.click()
                await asyncio.sleep(1)
                modal_after = await page.query_selector(".d-modal-mask")
                log(f"  点击X后弹窗仍存在: {bool(modal_after)}")
            else:
                log("方法1: 未找到X按钮")

            # 测试方法2: 找取消/关闭按钮
            if await page.query_selector(".d-modal-mask"):
                cancel_btn = await page.query_selector("button:has-text('取消'), button:has-text('关闭'), button:has-text('跳过'), .d-button:has-text('取消')")
                if cancel_btn:
                    log("方法2: 找到取消/关闭按钮，尝试点击")
                    await cancel_btn.click()
                    await asyncio.sleep(1)
                    modal_after2 = await page.query_selector(".d-modal-mask")
                    log(f"  点击取消后弹窗仍存在: {bool(modal_after2)}")
                else:
                    log("方法2: 未找到取消/关闭按钮")

            # 测试方法3: 按 Escape
            if await page.query_selector(".d-modal-mask"):
                log("方法3: 尝试按 Escape")
                await page.keyboard.press("Escape")
                await asyncio.sleep(1)
                modal_after3 = await page.query_selector(".d-modal-mask")
                log(f"  Escape后弹窗仍存在: {bool(modal_after3)}")

            # 测试方法4: JS 强制移除 mask
            if await page.query_selector(".d-modal-mask"):
                log("方法4: JS 强制移除 d-modal-mask")
                await page.evaluate("() => { document.querySelectorAll('.d-modal-mask').forEach(m => m.remove()); }")
                await asyncio.sleep(0.5)
                modal_after4 = await page.query_selector(".d-modal-mask")
                log(f"  JS移除后弹窗仍存在: {bool(modal_after4)}")

            # 测试方法5: JS 移除整个 modal 容器
            if await page.query_selector(".d-modal-mask"):
                log("方法5: JS 移除整个 modal 相关元素")
                await page.evaluate("""() => {
                    document.querySelectorAll('.d-modal-mask, .d-modal, [class*="modal"]').forEach(m => m.remove());
                }""")
                await asyncio.sleep(0.5)
                modal_after5 = await page.query_selector(".d-modal-mask")
                log(f"  JS移除所有modal后弹窗仍存在: {bool(modal_after5)}")
        else:
            log("当前详情页无弹窗")

        # 确保弹窗已关闭后再测试收藏
        await page.evaluate("() => { document.querySelectorAll('.d-modal-mask, .d-modal').forEach(m => m.remove()); }")
        await asyncio.sleep(0.5)

        # 测试收藏功能
        log("=== 收藏功能测试 ===")
        collect_btn = await page.query_selector("button:has-text('收藏'), .d-button:has-text('收藏')")
        if collect_btn:
            btn_text = await collect_btn.inner_text()
            btn_class = await collect_btn.get_attribute("class") or ""
            log(f"找到收藏按钮: 文本='{btn_text.strip()}', class={btn_class}")

            # 截图记录点击前
            await page.screenshot(path="/data/arachne/logs/reflect/2026-04-28_reflect_collect_before.png")

            # 检查按钮是否 disabled
            is_disabled = 'disabled' in btn_class
            log(f"按钮是否 disabled: {is_disabled}")

            if is_disabled:
                log("收藏按钮为 disabled 状态，无法点击 — 这是权限限制")
            else:
                # 点击收藏
                await collect_btn.click()
                await asyncio.sleep(2)

            # 截图记录点击后
            await page.screenshot(path="/data/arachne/logs/reflect/2026-04-28_reflect_collect_after.png")

            # 检查按钮文本是否变化
            btn_text_after = await collect_btn.inner_text()
            log(f"点击后按钮文本: '{btn_text_after.strip()}'")

            # 检查是否有 toast
            toast = await page.query_selector(".d-toast, .toast, [class*=toast]")
            log(f"Toast 存在: {bool(toast)}")

            # 检查是否有收藏数变化或其他UI反馈
            # 有些网站会显示"已收藏"或改变按钮颜色
        else:
            log("未找到收藏按钮")

        # 记录当前详情页状态
        log("=== 详情页状态记录 ===")
        page_text = await page.inner_text("body")

        # 检查数据更新日期
        if "数据更新至" in page_text:
            import re
            match = re.search(r'数据更新至[：:]\s*(\d{4}-\d{2}-\d{2})', page_text)
            if match:
                log(f"数据更新日期: {match.group(1)}")
            else:
                log("找到'数据更新至'但无法提取日期")
        else:
            log("未找到'数据更新至'文本")

        # 判断状态
        has_data_overview = "数据概览" in page_text
        has_note_data = "笔记数据" in page_text
        has_fan_analysis = "粉丝分析" in page_text
        tab_count = sum([has_data_overview, has_note_data, has_fan_analysis])

        if tab_count >= 3:
            status = "A-完整"
        elif "暂未入驻" in page_text:
            status = "B-暂未入驻"
        elif "账号注销" in page_text:
            status = "C-重度受限（账号注销）"
        else:
            status = f"未知（tab数={tab_count}）"

        log(f"详情页状态: {status}")

        # 保存结果
        result_path = "/data/arachne/logs/reflect/2026-04-28_reflect_detail_results.json"
        with open(result_path, "w") as f:
            json.dump(RESULTS, f, ensure_ascii=False, indent=2)
        log(f"结果已保存到 {result_path}")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
