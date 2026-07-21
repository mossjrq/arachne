#!/usr/bin/env python3
"""自省系统浏览器学习脚本 - 小红书蒲公英"""
import asyncio
import json
from datetime import datetime
from playwright.async_api import async_playwright

LOG_FILE = "/data/arachne/logs/reflect/2026-04-29_session.log"

# 历史UID用于状态验证
HISTORY_UIDS = [
    "5df74d750000000001005633",
    "5c3421a5000000001201f224", 
    "5c66f8520000000012035f0b",
]

# 更多UID用于A状态搜索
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
    """关闭弹窗"""
    close_btn = await page.query_selector(".d-modal-close, .close-icon")
    if close_btn:
        try:
            await close_btn.click()
            await asyncio.sleep(0.5)
            log("关闭弹窗成功")
            return True
        except Exception as e:
            log(f"关闭弹窗失败: {e}")
            return False
    # 尝试JS移除
    await page.evaluate('''() => {
        const masks = document.querySelectorAll(".d-modal-mask");
        masks.forEach(m => m.remove());
    }''')
    return True

async def check_login_state(page):
    """检查登录态"""
    await page.goto("https://pgy.xiaohongshu.com/solar/pre-trade/home", timeout=30000)
    await asyncio.sleep(3)
    url = page.url
    if "/website-login" in url or url == "https://pgy.xiaohongshu.com/":
        log(f"登录态异常: {url}")
        return False
    account_type = await page.evaluate('''() => {
        const el = document.querySelector(".account-info") || document.querySelector("[class*='account']");
        return el ? el.textContent.trim() : null;
    }''')
    log(f"当前页面: {url}, 账号信息: {account_type}")
    return True

async def inspect_list_page(page):
    """检查列表页状态"""
    log("--- 列表页检查 ---")
    await page.goto("https://pgy.xiaohongshu.com/solar/pre-trade/note/kol", timeout=30000)
    await asyncio.sleep(5)

    # 先关闭弹窗
    await close_modal(page)

    # 检查 micro-app-wrapper
    wrapper_display = await page.evaluate('''() => {
        const w = document.querySelector(".micro-app-wrapper");
        if (!w) return "NOT_FOUND";
        return window.getComputedStyle(w).display;
    }''')
    log(f"micro-app-wrapper display: {wrapper_display}")

    # 检查弹窗
    has_modal = await page.evaluate('''() => {
        return !!document.querySelector(".d-modal-mask");
    }''')
    log(f"列表页弹窗存在: {has_modal}")

    # 检查卡片数量
    card_count = await page.evaluate('''() => {
        return document.querySelectorAll(".kol-card-container").length;
    }''')
    log(f"卡片数量: {card_count}")

    # 强制显示 wrapper 后检查
    if wrapper_display == "none":
        await page.evaluate('''() => {
            const w = document.querySelector(".micro-app-wrapper");
            if (w) w.style.display = "block";
        }''')
        await asyncio.sleep(1)
        visible_cards = await page.evaluate('''() => {
            return Array.from(document.querySelectorAll(".kol-card-container"))
                .filter(c => c.getBoundingClientRect().width > 0).length;
        }''')
        log(f"强制显示后可见卡片: {visible_cards}")

    # 检查筛选条件结构
    filter_items = await page.evaluate('''() => {
        return Array.from(document.querySelectorAll(".common-filter-type, .common-filter-item"))
            .map(el => el.textContent.trim().substring(0, 50))
            .filter(t => t.length > 0);
    }''')
    log(f"筛选条件项(前5): {filter_items[:5]}")

    # 展开博主画像筛选
    try:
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
    except Exception as e:
        log(f"展开筛选失败: {e}")

    # 检查下拉中的确定/重置按钮 - 通过JS展开下拉
    try:
        await page.evaluate('''() => {
            const selects = Array.from(document.querySelectorAll(".custom-selector__button, .d-select"));
            for (const s of selects) {
                if (s.textContent.includes("性别") || s.closest("[class*='filter']")) {
                    s.click();
                    break;
                }
            }
        }''')
        await asyncio.sleep(1)
        btn_texts = await page.evaluate('''() => {
            return Array.from(document.querySelectorAll(".d-button"))
                .map(b => b.textContent.trim())
                .filter(t => t.includes("确定") || t.includes("重置") || t.includes("清空"));
        }''')
        log(f"下拉中的按钮: {btn_texts}")
    except Exception as e:
        log(f"检查下拉按钮失败: {e}")

    # 尝试点击筛选+确定流程
    try:
        await page.evaluate('''() => {
            // 找到性别筛选区域
            const filters = Array.from(document.querySelectorAll(".common-filter-thrid, [class*='filter']"));
            for (const f of filters) {
                if (f.textContent.includes("性别")) {
                    const btn = f.querySelector(".custom-selector__button, button");
                    if (btn) btn.click();
                    break;
                }
            }
        }''')
        await asyncio.sleep(1)
        # 检查是否有确定按钮
        confirm_btns = await page.query_selector_all(".d-button")
        for btn in confirm_btns:
            text = await btn.text_content()
            if text and "确定" in text:
                log(f"找到确定按钮")
                break
    except Exception as e:
        log(f"筛选流程测试失败: {e}")

    return wrapper_display, has_modal, card_count

async def inspect_detail_page(page, uid):
    """检查详情页状态"""
    log(f"--- 详情页检查 UID={uid} ---")
    await page.goto(f"https://pgy.xiaohongshu.com/solar/pre-trade/blogger-detail/{uid}", timeout=30000)
    await asyncio.sleep(3)

    # 关闭弹窗
    await close_modal(page)

    # 检查Tab数量
    tabs = await page.evaluate('''() => {
        return Array.from(document.querySelectorAll(".d-tabs-header-label"))
            .map(t => t.textContent.trim());
    }''')
    log(f"Tab列表: {tabs}")

    # 检查粉丝数
    fan_count = await page.evaluate('''() => {
        const els = Array.from(document.querySelectorAll("*"));
        for (const el of els) {
            if (el.textContent && el.textContent.trim() === "粉丝数") {
                const parent = el.parentElement;
                if (parent) {
                    const all = parent.querySelectorAll("span, div, p");
                    for (const a of all) {
                        const t = a.textContent.trim();
                        if (/^[\d,.万]+$/.test(t) || t === "--") return t;
                    }
                }
            }
        }
        return "NOT_FOUND";
    }''')
    log(f"粉丝数: {fan_count}")

    # 检查报价
    price = await page.evaluate('''() => {
        const els = Array.from(document.querySelectorAll("*"));
        for (const el of els) {
            if (el.textContent && el.textContent.includes("图文笔记一口价")) {
                const parent = el.closest("[class*='price']") || el.parentElement;
                if (parent) {
                    const all = parent.querySelectorAll("span, div, p");
                    for (const a of all) {
                        const t = a.textContent.trim();
                        if (t.includes("¥") || t.includes("暂未入驻") || t.includes("账号注销") || t === "--") return t;
                    }
                }
            }
        }
        return "NOT_FOUND";
    }''')
    log(f"图文笔记一口价: {price}")

    # 检查是否有"数据概览"区域（B状态特征）
    has_data_overview = await page.evaluate('''() => {
        return !!document.querySelector(".note-data__title") ||
               Array.from(document.querySelectorAll("*")).some(e => e.textContent && e.textContent.includes("数据概览"));
    }''')
    log(f"有数据概览区域: {has_data_overview}")

    # 检查收藏按钮
    collect_disabled = await page.evaluate('''() => {
        const btn = Array.from(document.querySelectorAll("button, .d-button"))
            .find(b => b.textContent && b.textContent.includes("收藏"));
        return btn ? (btn.disabled || btn.classList.contains("disabled")) : "NOT_FOUND";
    }''')
    log(f"收藏按钮disabled: {collect_disabled}")

    # 检查邀约按钮
    invite_disabled = await page.evaluate('''() => {
        const btn = Array.from(document.querySelectorAll("button, .d-button"))
            .find(b => b.textContent && b.textContent.includes("邀约"));
        return btn ? (btn.disabled || btn.classList.contains("disabled")) : "NOT_FOUND";
    }''')
    log(f"邀约按钮disabled: {invite_disabled}")

    # 检查数据更新日期
    update_date = await page.evaluate('''() => {
        const els = Array.from(document.querySelectorAll("*"));
        for (const el of els) {
            if (el.textContent && el.textContent.includes("数据更新至")) {
                return el.textContent.trim();
            }
        }
        return "NOT_FOUND";
    }''')
    log(f"数据更新日期: {update_date}")

    # 判断状态
    if len(tabs) >= 3:
        status = "A-完整"
    elif has_data_overview:
        status = "B-暂未入驻"
    else:
        status = "C-重度受限"
    log(f"判定状态: {status}")

    return status, tabs, fan_count, price, has_data_overview, collect_disabled, invite_disabled

async def explore_new_features(page):
    """探索新功能"""
    log("--- 探索首页新功能 ---")
    await page.goto("https://pgy.xiaohongshu.com/solar/pre-trade/home", timeout=30000)
    await asyncio.sleep(3)

    # 检查导航菜单
    nav_items = await page.evaluate('''() => {
        return Array.from(document.querySelectorAll(".nav-item, .menu-item, [class*='nav']"))
            .map(n => n.textContent.trim())
            .filter(t => t.length > 0 && t.length < 50);
    }''')
    log(f"导航菜单项: {nav_items}")

    # 检查首页推荐卡片结构
    cards = await page.evaluate('''() => {
        return Array.from(document.querySelectorAll(".card-wrapper")).slice(0, 3).map(c => {
            return {
                name: c.querySelector(".distributor-name, .d-text")?.textContent?.trim() || "",
                tags: Array.from(c.querySelectorAll(".d-tag")).map(t => t.textContent.trim()),
                has_uid_link: !!c.querySelector("a[href*='blogger-detail']")
            };
        });
    }''')
    for c in cards:
        log(f"推荐卡片: {c}")

    # 检查是否有新页面链接
    all_links = await page.evaluate('''() => {
        return Array.from(document.querySelectorAll("a[href]"))
            .map(a => a.getAttribute("href"))
            .filter(h => h.includes("/solar/"))
            .slice(0, 20);
    }''')
    log(f"页面内链接(前20): {all_links}")

async def main():
    with open(LOG_FILE, "w") as f:
        f.write(f"# 自省学习日志 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")

    async with async_playwright() as p:
        log("尝试连接 CDP 端口 9328...")
        try:
            browser = await p.chromium.connect_over_cdp("http://localhost:9328")
            context = browser.contexts[0]
            page = await context.new_page()
            log("成功连接浏览器 9328")
        except Exception as e:
            log(f"连接9328失败: {e}")
            return

        # 1. 检查登录态
        logged_in = await check_login_state(page)
        if not logged_in:
            log("登录态异常，尝试备用浏览器...")
            await browser.close()
            try:
                browser = await p.chromium.connect_over_cdp("http://localhost:9330")
                context = browser.contexts[0]
                page = await context.new_page()
                logged_in = await check_login_state(page)
                if not logged_in:
                    log("备用浏览器也登录异常，结束自省")
                    return
            except Exception as e2:
                log(f"备用浏览器也失败: {e2}")
                return

        # 2. 检查列表页
        wrapper_display, has_modal, card_count = await inspect_list_page(page)

        # 3. 验证历史UID状态
        results = []
        for uid in HISTORY_UIDS:
            try:
                status, tabs, fan, price, has_do, collect_d, invite_d = await inspect_detail_page(page, uid)
                results.append({
                    "uid": uid, "status": status, "tabs": tabs,
                    "fan": fan, "price": price, "has_data_overview": has_do,
                    "collect_disabled": collect_d, "invite_disabled": invite_d
                })
            except Exception as e:
                log(f"UID {uid} 检查失败: {e}")

        # 4. 探索首页新功能
        await explore_new_features(page)

        # 汇总
        log("\n=== 学习汇总 ===")
        log(f"列表页: wrapper={wrapper_display}, 弹窗={has_modal}, 卡片={card_count}")
        for r in results:
            log(f"UID {r['uid'][:12]}...: {r['status']}, 粉丝={r['fan']}, 报价={r['price']}, 收藏disabled={r['collect_disabled']}")

        await browser.close()
        log("自省完成")

if __name__ == "__main__":
    asyncio.run(main())
