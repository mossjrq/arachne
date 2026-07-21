#!/usr/bin/env python3
"""
第二十九次自省 — 2026-04-30
连接9328和9330，跨账号对比验证：
1. 登录态 2. 弹窗关闭 3. 筛选按钮顺序 4. 美妆disabled 5. 筛选权限
6. 详情页状态 7. 收藏按钮
"""

import json, time
from playwright.sync_api import sync_playwright

PORTS = [9328, 9330]
HISTORY_UIDS = [
    "5df74d750000000001005633",
    "5c3421a5000000001201f224",
    "5c66f8520000000012035f0b",
]
RESULTS = {}

def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}")

def check_login(page, port):
    """检查登录态：导航首页，看是否被重定向"""
    page.goto("https://pgy.xiaohongshu.com/solar/pre-trade/home", wait_until="domcontentloaded", timeout=30000)
    time.sleep(3)
    url = page.url
    user_id = page.evaluate("() => localStorage.getItem('userId') || ''")
    # 检查页面是否有子账号标识
    sub_account = page.evaluate("""() => {
        const el = document.querySelector('.sub-account-name, .company-name, [class*="account"]');
        return el ? el.textContent.trim() : '';
    }
    """)
    has_modal = page.evaluate("() => !!document.querySelector('.d-modal-mask')")
    return {
        "url": url,
        "userId": user_id,
        "sub_account": sub_account,
        "has_modal": has_modal,
    }

def close_modal_js(page):
    """JS移除弹窗"""
    page.evaluate('() => { const m = document.querySelector(".d-modal-mask"); if(m) m.remove(); }')
    time.sleep(1)
    return page.evaluate("() => !!document.querySelector('.d-modal-mask')")

def get_filter_buttons(page):
    """获取筛选按钮列表"""
    btns = page.evaluate("""() => {
        const buttons = Array.from(document.querySelectorAll('.custom-selector__button'));
        return buttons.map((b, i) => ({
            index: i,
            text: b.textContent.trim(),
            disabled: b.className.includes('disabled') || b.disabled,
            className: b.className,
        }));
    }""")
    return btns

def check_filter_effect(page):
    """验证筛选是否生效：获取列表前几张卡片名称"""
    cards = page.evaluate("""() => {
        const w = document.querySelector('.micro-app-wrapper');
        if(w && w.style.display !== 'block') w.style.display = 'block';
        const cards = Array.from(document.querySelectorAll('.kol-card-container'));
        return cards.slice(0, 5).map(c => {
            const nameEl = c.querySelector('.distributor-name');
            return nameEl ? nameEl.textContent.trim() : '';
        }).filter(x => x);
    }""")
    return cards

def check_detail_state(page, uid):
    """检查详情页状态"""
    page.goto(f"https://pgy.xiaohongshu.com/solar/pre-trade/blogger-detail/{uid}", wait_until="domcontentloaded", timeout=30000)
    time.sleep(3)
    # 移除弹窗
    page.evaluate('() => { const m = document.querySelector(".d-modal-mask"); if(m) m.remove(); }')
    time.sleep(1)

    # 获取页面全文，用于判断状态
    full_text = page.evaluate("() => document.body.innerText")

    # 检查字段 - 用更通用的方式
    fans = page.evaluate("""() => {
        // 找包含"粉丝"的元素，获取旁边的数值
        const all = Array.from(document.querySelectorAll('*'));
        for(const el of all) {
            if(el.children.length === 0 && el.textContent.trim() === '粉丝') {
                // 找兄弟元素或父元素的文本
                const parent = el.parentElement;
                if(parent) return parent.textContent.trim();
            }
        }
        return '';
    }""")

    # 报价：查找包含"图文"或"视频"的元素文本
    quote = page.evaluate("""() => {
        const all = Array.from(document.querySelectorAll('*'));
        for(const el of all) {
            const text = el.textContent.trim();
            if(el.children.length === 0 && (text.includes('图文笔记') || text.includes('视频笔记'))) {
                // 找父级获取更多上下文
                const parent = el.parentElement;
                if(parent && parent.textContent.length < 100) return parent.textContent.trim();
            }
        }
        return '';
    }""")

    # Tab数量
    tabs = page.evaluate("""() => {
        return Array.from(document.querySelectorAll('.d-tabs-header-label')).map(t => t.textContent.trim());
    }""")

    # 收藏按钮
    fav = page.evaluate("""() => {
        const btns = Array.from(document.querySelectorAll('button, .d-button'));
        const btn = btns.find(b => b.textContent.includes('收藏'));
        if(!btn) return {exists: false};
        return {exists: true, disabled: btn.disabled || btn.className.includes('disabled'), className: btn.className};
    }""")
    # 邀约按钮
    invite = page.evaluate("""() => {
        const btns = Array.from(document.querySelectorAll('button, .d-button'));
        const btn = btns.find(b => b.textContent.includes('邀约'));
        if(!btn) return {exists: false};
        return {exists: true, disabled: btn.disabled || btn.className.includes('disabled')};
    }""")

    # 更鲁棒的状态判断：基于全文
    has_fans_dash = '--' in full_text and '粉丝' in full_text
    has_zhuxiao = '账号注销' in full_text
    has_zanruzhu = '暂未入驻' in full_text
    tab_count = len(tabs)

    if has_zhuxiao or ('粉丝' in full_text and '--' in full_text.split('粉丝')[1][:20]):
        state = 'C-重度受限'
    elif has_zanruzhu:
        state = 'B-暂未入驻'
    elif tab_count >= 2:
        state = 'A-完整'
    else:
        state = '未知'

    return {
        "fans": fans[:50],
        "quote": quote[:50],
        "tabs": tabs,
        "tab_count": tab_count,
        "fav": fav,
        "invite": invite,
        "state": state,
        "has_zhuxiao": has_zhuxiao,
        "has_zanruzhu": has_zanruzhu,
    }

def main():
    with sync_playwright() as p:
        for port in PORTS:
            log(f"===== 连接端口 {port} =====")
            try:
                browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                context = browser.contexts[0] if browser.contexts else browser.new_context()
                page = context.pages[0] if context.pages else context.new_page()

                port_result = {}

                # 1. 登录态
                log(f"{port}: 检查登录态...")
                login_info = check_login(page, port)
                port_result["login"] = login_info
                log(f"  url={login_info['url']}, userId={login_info['userId'][:20] if login_info['userId'] else '空'}, modal={login_info['has_modal']}")

                if 'pgy.xiaohongshu.com' not in login_info['url'] or not login_info['userId']:
                    log(f"{port}: 登录态异常，跳过")
                    RESULTS[port] = port_result
                    browser.close()
                    continue

                # 2. 弹窗关闭
                if login_info['has_modal']:
                    log(f"{port}: 弹窗存在，JS移除...")
                    still_has = close_modal_js(page)
                    port_result["modal_close"] = {"js_removed": True, "still_has": still_has}
                    log(f"  JS移除后弹窗仍存在: {still_has}")
                else:
                    port_result["modal_close"] = {"js_removed": False, "note": "无弹窗"}

                # 3. 导航到列表页
                log(f"{port}: 导航到列表页...")
                page.goto("https://pgy.xiaohongshu.com/solar/pre-trade/note/kol", wait_until="domcontentloaded", timeout=30000)
                time.sleep(3)
                # 移除列表页弹窗
                page.evaluate('() => { const m = document.querySelector(".d-modal-mask"); if(m) m.remove(); }')
                time.sleep(1)

                # 4. 筛选按钮
                log(f"{port}: 获取筛选按钮...")
                btns = get_filter_buttons(page)
                port_result["filter_buttons"] = {
                    "count": len(btns),
                    "buttons": btns,
                }
                log(f"  共 {len(btns)} 个按钮")
                # 检查美妆按钮
                beauty = [b for b in btns if '美妆' in b['text']]
                if beauty:
                    port_result["beauty_disabled"] = beauty[0]['disabled']
                    log(f"  美妆按钮 disabled={beauty[0]['disabled']}")

                # 5. 筛选权限验证
                log(f"{port}: 验证筛选权限...")
                baseline = check_filter_effect(page)
                port_result["filter_baseline"] = baseline
                log(f"  基线卡片: {baseline[:3]}")

                # 尝试点击性别筛选
                # 先找到"性别"按钮
                gender_btn_idx = None
                for i, b in enumerate(btns):
                    if b['text'] == '性别' and not b['disabled']:
                        gender_btn_idx = i
                        break
                if gender_btn_idx is not None:
                    try:
                        # 点击性别按钮展开下拉
                        page.evaluate(f"""() => {{
                            const btns = document.querySelectorAll('.custom-selector__button');
                            if(btns[{gender_btn_idx}]) btns[{gender_btn_idx}].click();
                        }}""")
                        time.sleep(2)
                        # 点击"男"选项
                        page.evaluate("""() => {
                            const opts = Array.from(document.querySelectorAll('.d-option-name .d-text'));
                            for(const opt of opts) {
                                if(opt.textContent.trim() === '男') {
                                    opt.closest('.d-grid-item')?.querySelector('.d-option-handler')?.click();
                                    break;
                                }
                            }
                        }""")
                        time.sleep(3)
                        after = check_filter_effect(page)
                        port_result["filter_after"] = after
                        port_result["filter_works"] = after != baseline
                        log(f"  筛选后卡片: {after[:3]}, 生效={after != baseline}")
                    except Exception as e:
                        port_result["filter_error"] = str(e)
                        log(f"  筛选测试异常: {e}")
                else:
                    port_result["filter_works"] = False
                    port_result["filter_note"] = "未找到可用性别按钮"

                # 6. 详情页状态验证
                log(f"{port}: 验证详情页状态...")
                detail_results = {}
                for uid in HISTORY_UIDS:
                    try:
                        dr = check_detail_state(page, uid)
                        detail_results[uid] = dr
                        log(f"  {uid[:8]}... state={dr['state']}, fans={dr['fans']}, quote={dr['quote'][:20] if dr['quote'] else '空'}")
                    except Exception as e:
                        detail_results[uid] = {"error": str(e)}
                        log(f"  {uid[:8]}... 异常: {e}")
                port_result["detail_states"] = detail_results

                RESULTS[port] = port_result
                browser.close()

            except Exception as e:
                log(f"{port}: 连接或执行失败: {e}")
                RESULTS[port] = {"error": str(e)}

        # 输出结果
        with open("/data/arachne/logs/reflect/2026-04-30_reflect_29th_results.json", "w") as f:
            json.dump(RESULTS, f, ensure_ascii=False, indent=2)
        log("结果已写入 JSON")

if __name__ == "__main__":
    main()
