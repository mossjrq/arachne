#!/usr/bin/env python3
"""
蒲公英博主详情 — 网络请求拦截模式
CDP 连接 → 导航详情页 → 监听所有 API 响应 → 存原始数据
"""
import argparse
import csv
import json
import os
import re
import sys
import time
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from common.browser import connect_cdp, disconnect_cdp, refresh_cdp_page
from common.csv_writer import append_row, read_existing_ids, error_csv_path
from common.logger import get_logger
from playwright.sync_api import sync_playwright

logger = get_logger("pgy_network_capture")

BASE_URL = "https://pgy.xiaohongshu.com/solar/pre-trade/blogger-detail"

# API URL patterns to capture (filter out static assets)
API_PATTERNS = [r"/api/", r"/solar/"]


def is_api_url(url):
    """Check if URL is an API call (not static asset)."""
    for pattern in API_PATTERNS:
        if re.search(pattern, url):
            return True
    return False


def capture_detail_responses(page, user_id, output_dir):
    """Navigate to detail page, capture all API responses via CDP, return count."""
    captured = {}
    finished = False

    # Use CDP session for reliable Network monitoring
    cdp = page.context.new_cdp_session(page)

    def on_response_received(params):
        if finished:
            return
        resp = params.get("response", {})
        url = resp.get("url", "")
        status = resp.get("status", 0)
        if not is_api_url(url):
            return
        captured[params["requestId"]] = {
            "url": url,
            "status": status,
            "mimeType": resp.get("mimeType", ""),
        }

    cdp.on("Network.responseReceived", on_response_received)
    cdp.send("Network.enable")

    try:
        page.goto(f"{BASE_URL}/{user_id}", wait_until="domcontentloaded")
        page.wait_for_timeout(3000)

        # Close popups
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)

        # Wait for Vue to initialize and make API calls
        page.wait_for_timeout(7000)

        # Scroll down to trigger lazy-load sections
        page.evaluate("window.scrollTo(0, document.body.scrollHeight * 0.3)")
        page.wait_for_timeout(2000)

        page.evaluate("window.scrollTo(0, document.body.scrollHeight * 0.6)")
        page.wait_for_timeout(2000)

        # Wait for any late API calls
        page.wait_for_timeout(3000)

    finally:
        finished = True
        cdp.remove_listener("Network.responseReceived", on_response_received)
        # Get response bodies
        api_responses = []
        for request_id, info in captured.items():
            try:
                result = cdp.send("Network.getResponseBody", {"requestId": request_id})
                body = result.get("body", "")
                base64_encoded = result.get("base64Encoded", False)
                if base64_encoded:
                    body_fmt = "base64"
                else:
                    body_fmt = "text"
                api_responses.append({
                    "url": info["url"],
                    "status": info["status"],
                    "mimeType": info["mimeType"],
                    "body_format": body_fmt,
                    "body": body,
                })
            except Exception as e:
                api_responses.append({
                    "url": info["url"],
                    "status": info["status"],
                    "error": str(e)[:500],
                })

    # Save
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"{user_id}.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(api_responses, f, ensure_ascii=False)

    return len(api_responses)


def main():
    parser = argparse.ArgumentParser(description="蒲公英博主详情 - 网络拦截")
    parser.add_argument("--cdp-endpoint", required=True, help="CDP 地址")
    parser.add_argument("--output-dir", dest="output_dir", help="输出目录")
    parser.add_argument("--output", dest="output_dir", help="输出目录（兼容 runner 接口）")
    parser.add_argument("--id-file", required=True, help="包含 user_id 的 CSV 文件")
    parser.add_argument("--start-line", type=int, required=True, help="起始行号")
    parser.add_argument("--end-line", type=int, required=True, help="结束行号")
    parser.add_argument("--skip-existing", action="store_true", help="跳过已有 output 的 ID")
    parser.add_argument("--delay", type=int, default=180, help="请求间隔秒数")
    args = parser.parse_args()

    # 如果 output_dir 指向已存在的文件，取其所在目录+文件名（不含扩展名）作为输出目录
    if args.output_dir and os.path.isfile(args.output_dir):
        dir_name = os.path.dirname(args.output_dir) or "."
        base_name = os.path.splitext(os.path.basename(args.output_dir))[0]
        args.output_dir = os.path.join(dir_name, base_name)

    # Read IDs
    ids = []
    with open(args.id_file, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)  # skip header
        for i, row in enumerate(reader, start=2):
            if i < args.start_line:
                continue
            if i > args.end_line:
                break
            if row and row[0].strip():
                ids.append(row[0].strip())

    logger.info(f"分配 {len(ids)} 个 ID (行 {args.start_line}-{args.end_line})")

    # Count existing outputs
    existing = set()
    if args.skip_existing:
        output_dir = args.output_dir
        if os.path.isdir(output_dir):
            for fname in os.listdir(output_dir):
                if fname.endswith(".json"):
                    existing.add(fname.replace(".json", ""))
        logger.info(f"已有 {len(existing)} 个输出，需采集 {len(ids) - len(existing)} 个")

    # Index file for tracking
    index_path = os.path.join(args.output_dir, "_index.csv")

    # Connect CDP
    pw = sync_playwright().start()
    browser, context, page = connect_cdp(pw, args.cdp_endpoint)
    logger.info(f"已连接 CDP: {args.cdp_endpoint}")

    success_count = 0
    fail_count = 0
    skip_count = 0

    try:
        for idx, uid in enumerate(ids):
            if uid in existing:
                skip_count += 1
                continue

            try:
                api_count = capture_detail_responses(page, uid, args.output_dir)

                # Log to index
                append_row(index_path, {
                    "user_id": uid,
                    "api_count": str(api_count),
                    "status": "ok",
                })

                success_count += 1

                if success_count % 10 == 0:
                    logger.info(
                        f"进度: {idx+1}/{len(ids)} "
                        f"(成功 {success_count}, 失败 {fail_count}, 跳过 {skip_count})"
                    )

                # Memory refresh every 200 requests
                if success_count % 200 == 0:
                    page = refresh_cdp_page(context, page)
                    logger.info("已刷新页面释放内存")

            except Exception as e:
                logger.error(f"失败 {uid}: {e}")
                traceback.print_exc()
                append_row(index_path, {
                    "user_id": uid,
                    "api_count": "0",
                    "status": f"error: {str(e)[:200]}",
                })
                fail_count += 1

            time.sleep(args.delay)

    except KeyboardInterrupt:
        logger.info("收到中断信号，正在退出...")
    finally:
        disconnect_cdp(browser, page)
        pw.stop()

    logger.info(
        f"完成: 成功 {success_count}, 失败 {fail_count}, 跳过 {skip_count}, "
        f"总计 {success_count + fail_count + skip_count}/{len(ids)}"
    )


if __name__ == "__main__":
    main()
