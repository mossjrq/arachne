#!/usr/bin/env python3
"""
自动化任务脚本模板

用于执行浏览器自动化操作（点赞、评论、关注等）。
产出：JSONL 操作日志，每行记录一次操作的详情。

退出码：
    0 = 所有操作执行完毕
    1 = 登录过期
    2 = 参数错误
    3 = 限流/频率限制
    4 = 状态不一致（页面状态与预期严重不符，需人工介入）

用法：
    python automation_base.py \
        --cdp-endpoint http://localhost:9302 \
        --output results/xiaohongshu/auto_like_001.jsonl \
        --completed-ops '["note_001", "note_002"]' \
        [其他自定义参数]

JSONL 格式：
    {"at":"2026-04-27T10:00:01","op":"navigate","target":"...","result":"success","before":null,"after":"...","error":null}
    {"at":"2026-04-27T10:00:03","op":"click","target":"button.like[data-note-id='note_003']","result":"success","before":"not_liked","after":"liked","error":null}
"""
import argparse
import json
import os
import sys
import time
from typing import Optional

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from common.browser import connect_cdp, disconnect_cdp
from common.logger import get_logger

logger = get_logger("automation")


def log_operation(output_path: str, op: str, target: str, result: str,
                  before: Optional[str] = None, after: Optional[str] = None,
                  error: Optional[str] = None):
    """写入一条操作日志到 JSONL 文件。"""
    record = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "op": op,
        "target": target,
        "result": result,
        "before": before,
        "after": after,
        "error": error,
    }
    with open(output_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def load_completed_ops(completed_ops_str: str) -> set:
    """从参数加载已完成的操作 target 集合。"""
    if not completed_ops_str:
        return set()
    try:
        return set(json.loads(completed_ops_str))
    except json.JSONDecodeError:
        logger.warning(f"解析 completed-ops 失败: {completed_ops_str}")
        return set()


def run_automation(cdp_endpoint: str, output_path: str, completed_ops: set,
                   custom_params: dict):
    """
    执行自动化操作。请在此函数中实现具体的业务逻辑。

    Args:
        cdp_endpoint: CDP 连接地址
        output_path: 操作日志输出路径（JSONL）
        completed_ops: 已完成的 target 集合（幂等跳过）
        custom_params: 自定义参数（来自 task JSON 的 params）

    Returns:
        exit_code (int): 0=成功, 1=登录过期, 3=限流, 4=状态不一致
    """
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    try:
        browser, context, page = connect_cdp(pw, cdp_endpoint)

        # ================================================================
        # TODO: 在此实现具体的自动化逻辑
        # ================================================================
        #
        # 示例：批量点赞
        # target_list = custom_params.get("target_list", [])
        # for target in target_list:
        #     if target in completed_ops:
        #         logger.info(f"跳过已完成的: {target}")
        #         continue
        #
        #     try:
        #         page.goto(f"https://xiaohongshu.com/note/{target}")
        #         page.wait_for_timeout(2000)
        #
        #         like_btn = page.locator(".like-button")
        #         if not like_btn.is_visible():
        #             log_operation(output_path, "click", target, "failed",
        #                          error="点赞按钮不存在")
        #             continue
        #
        #         is_liked = "liked" in (like_btn.get_attribute("class") or "")
        #         if is_liked:
        #             log_operation(output_path, "click", target, "skipped",
        #                          before="liked", after="liked")
        #             continue
        #
        #         like_btn.click()
        #         page.wait_for_timeout(1000)
        #
        #         # 检查是否成功
        #         new_class = like_btn.get_attribute("class") or ""
        #         if "liked" in new_class:
        #             log_operation(output_path, "click", target, "success",
        #                          before="not_liked", after="liked")
        #         else:
        #             log_operation(output_path, "click", target, "failed",
        #                          before="not_liked", error="点击后状态未变化")
        #
        #     except Exception as e:
        #         error_msg = str(e)
        #         if "登录" in error_msg or "login" in error_msg.lower():
        #             return 1  # 登录过期
        #         log_operation(output_path, "click", target, "failed",
        #                      error=error_msg)
        #
        # ================================================================

        logger.info("自动化操作执行完毕")
        return 0

    except Exception as e:
        error_msg = str(e)
        logger.error(f"执行失败: {error_msg}")
        if "登录" in error_msg or "login" in error_msg.lower():
            return 1
        return 4  # 状态不一致或其他错误

    finally:
        try:
            disconnect_cdp(browser, page)
        except Exception:
            pass
        pw.stop()


def main():
    parser = argparse.ArgumentParser(description="自动化任务脚本")
    parser.add_argument("--cdp-endpoint", required=True, help="CDP 连接地址")
    parser.add_argument("--output", required=True, help="操作日志输出路径（JSONL）")
    parser.add_argument("--completed-ops", default="", help="已完成的 target 列表（JSON 数组字符串）")
    parser.add_argument("--headless", action="store_true", help="无头模式")
    args, unknown = parser.parse_known_args()

    # 收集自定义参数
    custom_params = {}
    i = 0
    while i < len(unknown):
        if unknown[i].startswith("--"):
            key = unknown[i][2:].replace("-", "_")
            val = unknown[i + 1] if i + 1 < len(unknown) and not unknown[i + 1].startswith("--") else "true"
            custom_params[key] = val
            i += 2 if val != "true" else 1
        else:
            i += 1

    # 确保输出目录存在
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)

    # 加载已完成操作
    completed_ops = load_completed_ops(args.completed_ops)
    if completed_ops:
        logger.info(f"加载到 {len(completed_ops)} 个已完成的操作，将跳过")

    exit_code = run_automation(
        cdp_endpoint=args.cdp_endpoint,
        output_path=args.output,
        completed_ops=completed_ops,
        custom_params=custom_params,
    )

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
