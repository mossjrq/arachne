"""
通用任务执行器 (TaskRunner)

Arachne 勘察+规划后，生成 task JSON + 调用此 runner 执行。
Runner 是独立进程，不依赖 Claude Code 在线。

用法:
    python -m common.runner tasks/<platform>/<task_id>.json [--headless]

特性:
    - 内存去重（启动时从 CSV 加载已有 ID）
    - 断点自动保存（每完成一个 subtask 持久化进度）
    - 登录过期自动暂停
    - 限流打标退出，等蜂王巡检冷却恢复
"""
import argparse
import csv
import json
import os
import sys
import time
import traceback
from typing import Dict, List, Optional, Set
from dataclasses import dataclass, field, asdict
from enum import Enum

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from common.csv_writer import append_rows, read_existing_ids
from common.logger import get_logger, setup_file_logging

logger = get_logger("runner")


class SubtaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class Subtask:
    id: str
    action: str
    params: Dict
    status: str = SubtaskStatus.PENDING
    output_file: str = ""
    error: Optional[str] = None
    rows_fetched: int = 0
    ops_succeeded: int = 0
    ops_failed: int = 0
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


@dataclass
class TaskProgress:
    completed: int = 0
    total: int = 0
    failed: int = 0
    rows_total: int = 0
    ops_total: int = 0
    ops_succeeded: int = 0
    ops_failed: int = 0


class TaskRunner:
    """通用任务执行器。加载 task JSON，按依赖顺序执行 subtask。"""

    def __init__(self, task_path: str):
        self.task_path = task_path
        self.task_dir = os.path.dirname(task_path)
        self.project_dir = self._find_project_root()

        # 加载 task
        with open(task_path, "r", encoding="utf-8") as f:
            raw = json.load(f)

        self.task_id: str = raw["task_id"]
        self.platform: str = raw["platform"]
        self.type: str = raw.get("type", "crawler")  # "crawler" | "automation"
        self.description: str = raw.get("description", "")
        self.cookie_path: str = raw.get("cookie_path", "")
        self.cdp_endpoint: str = raw.get("cdp_endpoint", "")
        self.headless: bool = True

        # 加载 subtask
        self.subtasks: List[Subtask] = []
        for st in raw.get("subtasks", []):
            self.subtasks.append(Subtask(
                id=st["id"],
                action=st["action"],
                params=st.get("params", {}),
                status=st.get("status", SubtaskStatus.PENDING),
                output_file=st.get("output_file", ""),
                error=st.get("error"),
                rows_fetched=st.get("rows_fetched", 0),
                ops_succeeded=st.get("ops_succeeded", 0),
                ops_failed=st.get("ops_failed", 0),
                started_at=st.get("started_at"),
                completed_at=st.get("completed_at"),
            ))

        self.progress = TaskProgress(
            **{k: raw.get("progress", {}).get(k, 0)
               for k in ["completed", "total", "failed", "rows_total",
                         "ops_total", "ops_succeeded", "ops_failed"]}
        )
        self.progress.total = len(self.subtasks)

        # 去重集合: output_file -> 已爬过的 ID
        self.completed_ids: Dict[str, Set[str]] = {}

        # 账号信息
        self.accounts: List[Dict] = raw.get("accounts", [])
        self.current_account_idx: int = 0

    def _find_project_root(self) -> str:
        """向上查找项目根目录（包含 CLAUDE.md 的目录）。"""
        d = self.task_dir
        for _ in range(5):
            if os.path.exists(os.path.join(d, "CLAUDE.md")):
                return d
            d = os.path.dirname(d)
        return self.task_dir

    def save(self):
        """持久化当前任务状态到 JSON。write-then-rename 防损坏。"""
        data = {
            "task_id": self.task_id,
            "platform": self.platform,
            "type": self.type,
            "description": self.description,
            "cookie_path": self.cookie_path,
            "cdp_endpoint": getattr(self, "cdp_endpoint", ""),
            "status": self._overall_status(),
            "accounts": self.accounts,
            "subtasks": [asdict(st) for st in self.subtasks],
            "progress": asdict(self.progress),
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        tmp_path = self.task_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.task_path)

    def _overall_status(self) -> str:
        all_statuses = [st.status for st in self.subtasks]
        if all(s == SubtaskStatus.COMPLETED for s in all_statuses):
            return TaskStatus.COMPLETED
        if any(s == SubtaskStatus.FAILED for s in all_statuses):
            if any(s == SubtaskStatus.RUNNING for s in all_statuses):
                return TaskStatus.RUNNING
            return TaskStatus.PAUSED
        if any(s == SubtaskStatus.RUNNING for s in all_statuses):
            return TaskStatus.RUNNING
        if any(s == SubtaskStatus.COMPLETED for s in all_statuses):
            return TaskStatus.PAUSED
        return TaskStatus.PENDING

    def load_completed_ids(self, csv_path: str, id_column: str = "user_id") -> Set[str]:
        """从 CSV 文件加载已有 ID 到内存去重集合。"""
        abs_path = os.path.join(self.project_dir, csv_path) if not os.path.isabs(csv_path) else csv_path
        if not os.path.exists(abs_path):
            return set()

        ids = set()
        with open(abs_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if id_column in row and row[id_column]:
                    ids.add(row[id_column])
        logger.info(f"从 {csv_path} 加载了 {len(ids)} 个已有 ID")
        return ids

    def get_cookie_path(self) -> str:
        """获取当前账号的 cookie 路径，支持多账号轮换。"""
        if self.cookie_path:
            p = os.path.join(self.project_dir, self.cookie_path) if not os.path.isabs(self.cookie_path) else self.cookie_path
            if os.path.exists(p):
                return p

        # 从 accounts 中获取
        if self.accounts and self.current_account_idx < len(self.accounts):
            acc = self.accounts[self.current_account_idx]
            p = os.path.join(self.project_dir, acc.get("cookie_path", ""))
            if os.path.exists(p):
                return p

        raise FileNotFoundError("没有可用的 cookie 文件")

    def switch_account(self) -> bool:
        """切换到下一个账号。返回是否成功。"""
        self.current_account_idx += 1
        if self.current_account_idx < len(self.accounts):
            logger.info(f"切换到账号 {self.current_account_idx + 1}/{len(self.accounts)}")
            return True
        logger.error("所有账号已用完")
        return False

    def run(self):
        """按顺序执行所有未完成的 subtask。"""
        # 设置日志文件轮转
        log_file = os.path.join(self.task_dir, f"{self.task_id}.log")
        setup_file_logging(log_file)

        logger.info(f"开始执行任务 {self.task_id}: {self.description}")
        logger.info(f"共 {len(self.subtasks)} 个 subtask，已完成 {self.progress.completed}")

        # 预加载已有 ID（从所有输出 CSV）
        for st in self.subtasks:
            if st.output_file:
                self.completed_ids[st.output_file] = self.load_completed_ids(st.output_file)

        for i, st in enumerate(self.subtasks):
            if st.status == SubtaskStatus.COMPLETED:
                logger.info(f"[{i+1}/{len(self.subtasks)}] {st.id} 已完成，跳过")
                continue

            if st.status == SubtaskStatus.FAILED:
                logger.warning(f"[{i+1}/{len(self.subtasks)}] {st.id} 之前失败，重试")

            logger.info(f"[{i+1}/{len(self.subtasks)}] 执行 {st.id} ({st.action})...")
            st.status = SubtaskStatus.RUNNING
            st.started_at = time.strftime("%Y-%m-%dT%H:%M:%S")
            self.save()

            try:
                result = self._execute_subtask(st)
                st.status = SubtaskStatus.COMPLETED
                st.completed_at = time.strftime("%Y-%m-%dT%H:%M:%S")
                self.progress.completed += 1

                if self.type == "automation":
                    st.ops_succeeded = result.get("ops_succeeded", 0)
                    st.ops_failed = result.get("ops_failed", 0)
                    self.progress.ops_succeeded += result.get("ops_succeeded", 0)
                    self.progress.ops_failed += result.get("ops_failed", 0)
                    self.progress.ops_total += result.get("ops_succeeded", 0) + result.get("ops_failed", 0)
                    logger.info(f"  -> 完成，成功 {result.get('ops_succeeded', 0)} 次，失败 {result.get('ops_failed', 0)} 次")
                else:
                    st.rows_fetched = result.get("rows_fetched", 0)
                    self.progress.rows_total += result.get("rows_fetched", 0)
                    logger.info(f"  -> 完成，获取 {result.get('rows_fetched', 0)} 条数据")

            except LoginExpiredError:
                logger.error("登录过期，尝试切换账号...")
                if self.switch_account():
                    st.status = SubtaskStatus.PENDING  # 重置为待执行
                    logger.info("已切换账号，将继续执行")
                else:
                    st.status = SubtaskStatus.FAILED
                    st.error = "登录过期，无可用账号"
                    self.progress.failed += 1
                    logger.error("无可用账号，任务暂停")
                    self.save()
                    return

            except StateMismatchError as e:
                logger.error(f"状态不一致: {e}，停止执行等待人工介入")
                st.status = SubtaskStatus.FAILED
                st.error = f"状态不一致: {e}"
                self.progress.failed += 1
                self.save()
                return

            except RateLimitError as e:
                logger.warning(f"触发限流: {e}，打标退出等待冷却")
                st.status = SubtaskStatus.PENDING
                self._mark_rate_limited()
                self.save()
                return

            except Exception as e:
                logger.error(f"  -> 失败: {e}")
                traceback.print_exc()
                st.status = SubtaskStatus.FAILED
                st.error = str(e)
                self.progress.failed += 1

            self.save()

        final_status = self._overall_status()
        logger.info(f"任务结束: {final_status}")
        if self.type == "automation":
            logger.info(f"完成: {self.progress.completed}/{self.progress.total}, "
                         f"失败: {self.progress.failed}, "
                         f"操作: 成功 {self.progress.ops_succeeded} / 失败 {self.progress.ops_failed} / 总计 {self.progress.ops_total}")
        else:
            logger.info(f"完成: {self.progress.completed}/{self.progress.total}, "
                         f"失败: {self.progress.failed}, 总数据: {self.progress.rows_total} 条")

    def _execute_subtask(self, st: Subtask) -> dict:
        """执行单个 subtask：调用原子脚本。

        Returns:
            {"rows_fetched": int, "ops_succeeded": int, "ops_failed": int}
        """
        import subprocess

        # action 支持子目录格式：automation/auto_like → scripts/<platform>/automation/auto_like.py
        action_parts = st.action.split("/")
        script_path = os.path.join(self.project_dir, "scripts", self.platform, *action_parts) + ".py"
        if not os.path.exists(script_path):
            raise FileNotFoundError(f"脚本不存在: {script_path}")

        output = os.path.join(self.project_dir, st.output_file) if st.output_file else ""

        cmd = [
            sys.executable, script_path,
            "--output", output,
        ]

        # 优先使用 CDP 连接（硬性要求），无 CDP 时回退到 cookie 模式
        if self.cdp_endpoint:
            cmd.extend(["--cdp-endpoint", self.cdp_endpoint])
        else:
            cookie = self.get_cookie_path()
            cmd.extend(["--cookie", cookie])

        # 添加 params
        for k, v in st.params.items():
            cmd.extend([f"--{k.replace('_', '-')}", str(v)])

        # 添加 skip-existing（仅爬虫任务）
        if self.type == "crawler" and st.output_file and st.output_file in self.completed_ids:
            cmd.append("--skip-existing")

        # 自动化任务：传递已完成的操作列表（幂等加载）
        if self.type == "automation" and output and os.path.exists(output):
            completed_targets = self._load_completed_ops(output)
            if completed_targets:
                cmd.extend(["--completed-ops", json.dumps(completed_targets)])

        logger.info(f"  执行: {' '.join(cmd[:6])}...")
        # 不设超时——长任务可能跑几小时
        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.stdout:
            for line in result.stdout.strip().split("\n"):
                if "INFO" in line:
                    logger.info(f"  {line.split('INFO - ')[-1] if 'INFO - ' in line else line}")

        exit_code = result.returncode
        if exit_code == 1:
            raise LoginExpiredError("脚本报告登录过期")
        elif exit_code == 3:
            raise RateLimitError("脚本报告限流")
        elif exit_code == 4:
            raise StateMismatchError(result.stderr[-500:] if result.stderr else "脚本报告状态不一致")
        elif exit_code != 0:
            raise Exception(f"脚本退出码 {exit_code}: {result.stderr[-500:] if result.stderr else '无错误输出'}")

        # 统计结果
        stats = {"rows_fetched": 0, "ops_succeeded": 0, "ops_failed": 0}

        if self.type == "automation":
            if output and os.path.exists(output):
                stats["ops_succeeded"], stats["ops_failed"] = self._count_ops_from_jsonl(output)
        else:
            if output and os.path.exists(output):
                with open(output, "r", encoding="utf-8-sig") as f:
                    stats["rows_fetched"] = sum(1 for _ in csv.DictReader(f))

        return stats

    def _count_ops_from_jsonl(self, jsonl_path: str) -> tuple:
        """从 JSONL 操作日志统计成功/失败次数。"""
        succeeded = 0
        failed = 0
        try:
            with open(jsonl_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                        result = record.get("result", "")
                        if result == "success":
                            succeeded += 1
                        elif result == "failed":
                            failed += 1
                    except json.JSONDecodeError:
                        continue
        except Exception as e:
            logger.warning(f"统计 JSONL 失败: {e}")
        return succeeded, failed

    def _load_completed_ops(self, jsonl_path: str) -> list:
        """从 JSONL 操作日志加载已成功完成的 target 列表（用于幂等）。"""
        completed = []
        try:
            with open(jsonl_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                        if record.get("result") == "success":
                            target = record.get("target")
                            if target:
                                completed.append(target)
                    except json.JSONDecodeError:
                        continue
        except Exception:
            pass
        return completed

    def _mark_rate_limited(self):
        """在 task JSON 中标记限流时间，供 hive 巡检判断冷却。"""
        try:
            with open(self.task_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            data["rate_limited_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            tmp_path = self.task_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.task_path)
        except Exception as e:
            logger.error(f"标记限流失败: {e}")


class LoginExpiredError(Exception):
    pass


class RateLimitError(Exception):
    pass


class StateMismatchError(Exception):
    """页面状态与预期严重不符，需人工介入检查。"""
    pass


def main():
    parser = argparse.ArgumentParser(description="Arachne TaskRunner - 通用任务执行器")
    parser.add_argument("task_json", help="任务 JSON 文件路径")
    parser.add_argument("--headless", action="store_true", help="无头模式运行")
    args = parser.parse_args()

    if not os.path.exists(args.task_json):
        logger.error(f"任务文件不存在: {args.task_json}")
        sys.exit(2)

    runner = TaskRunner(args.task_json)
    runner.headless = args.headless
    runner.run()


if __name__ == "__main__":
    main()
