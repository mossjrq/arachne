#!/usr/bin/env python3
"""自省系统浏览器学习脚本第二轮 - 深入验证"""
import asyncio
from datetime import datetime
from playwright.async_api import async_playwright

LOG_FILE = "/data/arachne/logs/reflect/2026-04-29_session.log"

EXTRA_UIDS = [
    "5cc13a40000000001200c4a7",
    "5b3c6ac54eacab146b456b77",
    "5acdf4534eacab740ac93a91",
    "5b1e6e914eacab21e0f45f5b",
    "5be7a9fc910cf607a8819b1b",
]

def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")

async def close_modal(page):
    close_btn = await page.query_selector(".d-modal-close, .close-icon")
    if close_btn:
        try:
            await close_btn.click()
            await asyncio.sleep(0.5)
            return True
        except:
            pass
    await page.evaluate('''() => {
        const masks = document.querySelectorAll(".d-modal-mask");
        masks.forEach(m => m.remove());
    }''')
    return True

async def test_filter_confirm_flow(page):
    """测试筛选条件+确定按钮的完整生效流程"""
    log("--- 筛选+确定流程测试 ---")
    await page.goto("https://pgy.xiaohongshu.com/solar/pre-trade/note/kol", timeout=30000)
    await asyncio.sleep(5)
    await close_modal(page)

    # 强制显示wrapper
    await page.evaluate('''() => {
        const w = document.querySelector(".micro-app-wrapper");
        if (w) w.style.display = "block";
    }''')
    await asyncio.sleep(1)

    # 记录筛选前卡片
    before_names = await page.evaluate('''() => {
        return Array.from(document.querySelectorAll(".kol-card-container"))
            .slice(0, 5)
            .map(c => {
                const nameEl = c.querySelector(".distributor-name, .d-text");
                return nameEl ? nameEl.textContent.trim() : "";
            })
            .filter(n => n);
    }''')
    log(f"筛选前卡片(前5): {before_names}")

    # 展开博主画像区域
    await page.evaluate('''() => {
        const items = Array.from(document.querySelectorAll(".common-filter-item"));
        for (const item of items) {
            if (item.textContent.includes("博主画像")) {
                const arrow = item.querySelector(".d-icon");
                if (arrow) arrow.click();
                break;
            }
        }
    }''')
    await asyncio.sleep(1)

    # 点击性别筛选展开下拉
    await page.evaluate('''() => {
        const thrids = Array.from(document.querySelectorAll(".common-filter-thrid"));
        for (const t of thrids) {
            if (t.textContent.includes("性别")) {
                const btn = t.querySelector(".custom-selector__button, button, .d-select");
                if (btn) btn.click();
                break;
            }
        }
    }''')
    await asyncio.sleep(2)

    # 检查下拉内容
    options = await page.evaluate('''() => {
        return Array.from(document.querySelectorAll(".d-option-name .d-text"))
            .map(e => e.textContent.trim())
            .filter(t => t);
    }''')
    log(f"性别下拉选项: {options}")

    # 点击"男"选项
    await page.evaluate('''() => {
        const opts = Array.from(document.querySelectorAll(".d-option"));
        for (const o of opts) {
            const text = o.textContent.trim();
            if (text === "男") {
                o.click();
                break;
            }
        }
    }''')
    await asyncio.sleep(1)

    # 检查是否有确定按钮需要点击
    confirm_btn = await page.query_selector("text=确定")
    if confirm_btn:
        log("找到确定按钮，点击")
        await confirm_btn.click()
        await asyncio.sleep(3)
    else:
        log("未找到确定按钮")
        await asyncio.sleep(3)

    # 强制显示wrapper
    await page.evaluate('''() => {
        const w = document.querySelector(".micro-app-wrapper");
        if (w) w.style.display = "block";
    }''')
    await asyncio.sleep(1)

    # 记录筛选后卡片
    after_names = await page.evaluate('''() => {
        return Array.from(document.querySelectorAll(".kol-card-container"))
            .slice(0, 5)
            .map(c => {
                const nameEl = c.querySelector(".distributor-name, .d-text");
                return nameEl ? nameEl.textContent.trim() : "";
            })
            .filter(n => n);
    }''')
    log(f"筛选后卡片(前5): {after_names}")

    changed = before_names != after_names
    log(f"筛选前后卡片是否变化: {changed}")
    return changed

async def inspect_detail_page_v2(page, uid):
    """更精确的详情页检查"""
    log(f"--- 详情页检查 UID={uid} ---")
    await page.goto(f"https://pgy.xiaohongshu.com/solar/pre-trade/blogger-detail/{uid}", timeout=30000)
    await asyncio.sleep(3)
    await close_modal(page)

    # 获取页面文本内容用于分析
    page_text = await page.evaluate('''() => document.body.innerText''')

    # Tab
    tabs = await page.evaluate('''() => {
        return Array.from(document.querySelectorAll(".d-tabs-header-label"))
            .map(t => t.textContent.trim());
    }''')

    # 更精确的粉丝数提取
    fan_count = "NOT_FOUND"
    if "粉丝数" in page_text:
        # 尝试从文本中提取
        import re
        m = re.search(r'粉丝数\s*[:：]?\s*([\d,.万\-+]+)', page_text)
        if m:
            fan_count = m.group(1)

    # 报价
    price = "NOT_FOUND"
    if "图文笔记一口价" in page_text:
        m = re.search(r'图文笔记一口价\s*[:：]?\s*([^\n]+)', page_text)
        if m:
            price = m.group(1).strip()

    # 检查数据概览区域
    has_data_overview = "数据概览" in page_text or await page.evaluate(
        '''() => !!document.querySelector(".note-data__title")''')

    # 检查笔记案例区域内容
    notes_available = "暂无笔记案例" not in page_text

    # 收藏/邀约
    collect_disabled = "收藏" in page_text and await page.evaluate('''() => {
        const btn = Array.from(document.querySelectorAll("button, .d-button"))
            .find(b => b.textContent && b.textContent.includes("收藏"));
        return btn ? (btn.disabled || btn.classList.contains("disabled")) : "NOT_FOUND";
    }''')

    invite_disabled = await page.evaluate('''() => {
        const btn = Array.from(document.querySelectorAll("button, .d-button"))
            .find(b => b.textContent && b.textContent.includes("邀约"));
        return btn ? (btn.disabled || btn.classList.contains("disabled")) : "NOT_FOUND";
    }''')

    # 状态判定
    if len(tabs) >= 3:
        status = "A-完整"
    elif has_data_overview:
        status = "B-暂未入驻"
    else:
        status = "C-重度受限"

    log(f"状态: {status}, Tabs: {tabs}, 粉丝: {fan_count}, 报价: {price}, 笔记有数据: {notes_available}")
    log(f"收藏disabled: {collect_disabled}, 邀约disabled: {invite_disabled}")

    return status, tabs, fan_count, price, has_data_overview, notes_available, collect_disabled, invite_disabled

async def inspect_homepage_cards(page):
    """详细检查首页推荐卡片"""
    log("--- 首页推荐卡片详细检查 ---")
    await page.goto("https://pgy.xiaohongshu.com/solar/pre-trade/home", timeout=30000)
    await asyncio.sleep(3)

    cards = await page.evaluate('''() => {
        const wrappers = Array.from(document.querySelectorAll(".card-wrapper"));
        return wrappers.slice(0, 6).map((w, i) => {
            const content = w.querySelector(".card-content");
            if (!content) return null;
            const texts = Array.from(content.querySelectorAll("*")).map(e => e.textContent.trim()).filter(t => t);
            const tags = Array.from(content.querySelectorAll(".d-tag")).map(t => t.textContent.trim());
            return {
                index: i,
                allTexts: texts.slice(0, 10),
                tags: tags,
                hasHref: !!w.closest("a") || !!w.querySelector("a")
            };
        }).filter(c => c);
    }''')

    for c in cards:
        log(f"卡片{c['index']}: {c}")

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9328")
        context = browser.contexts[0]
        page = await context.new_page()

        # 1. 测试筛选+确定流程
        changed = await test_filter_confirm_flow(page)

        # 2. 测试额外UID
        results = []
        for uid in EXTRA_UIDS:
            try:
                status, tabs, fan, price, has_do, notes, collect_d, invite_d = await inspect_detail_page_v2(page, uid)
                results.append({"uid": uid, "status": status, "fan": fan, "price": price, "notes": notes})
            except Exception as e:
                log(f"UID {uid} 失败: {e}")

        # 3. 首页卡片
        await inspect_homepage_cards(page)

        log("\n=== 第二轮学习汇总 ===")
        log(f"筛选+确定流程卡片变化: {changed}")
        b_count = sum(1 for r in results if r["status"].startswith("B"))
        c_count = sum(1 for r in results if r["status"].startswith("C"))
        a_count = sum(1 for r in results if r["status"].startswith("A"))
        log(f"额外UID状态分布: A={a_count}, B={b_count}, C={c_count}")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
