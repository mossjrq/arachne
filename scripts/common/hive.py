"""
蜂群管理器 (Hive Manager)

Arachne 是蜂王，每个 runner 是一只工蜂。
hive.json 是蜂群登记簿，记录所有工蜂的状态。

核心原则: 工蜂死了自动重启，任务必须活下去。蜂王不问用户。
"""
import json
import os
import subprocess
import sys
import time
import csv
from datetime import datetime
from typing import Dict, List, Optional

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from common.logger import get_logger

logger = get_logger("hive")

HIVE_FILE = "data/hive.json"


class BeeStatus:
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"           # 暂停中（登录过期等）
    COMPLETED = "completed"
    FAILED = "failed"
    DEAD = "dead"               # 进程死了


class HiveManager:
    """蜂群管理器。管理所有 runner（工蜂）的生命周期。"""

    # 自动恢复的最大重启次数（防无限循环）
    MAX_RESTARTS = 10

    def __init__(self, project_root: str):
        self.project_root = project_root
        self.hive_path = os.path.join(project_root, HIVE_FILE)
        self.hive = self._load()

    def _load(self) -> dict:
        # 优先读主文件，损坏则读备份
        for path in [self.hive_path, self.hive_path + ".bak"]:
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        return json.load(f)
                except (json.JSONDecodeError, OSError):
                    continue
        return {"version": 1, "last_check": None, "bees": {}}

    def save(self):
        self.hive["last_check"] = datetime.now().isoformat()
        # write-then-rename: 先写临时文件，再原子替换，防崩溃损坏
        tmp_path = self.hive_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(self.hive, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.hive_path)

    # ===== 注册 =====

    def register(
        self,
        task_id: str,
        task_json: str,
        description: str,
        platform: str,
        account_csv: str = "",
        mission_id: str = "",
        task_type: str = "crawler",
    ) -> dict:
        bee = {
            "task_id": task_id,
            "task_json": task_json,
            "description": description,
            "platform": platform,
            "type": task_type,
            "account_csv": account_csv,
            "mission_id": mission_id,
            "status": BeeStatus.PENDING,
            "pid": None,
            "log_file": None,
            "registered_at": datetime.now().isoformat(),
            "started_at": None,
            "finished_at": None,
            "last_check_at": None,
            "last_progress": None,
            "restart_count": 0,
            "health_issues": [],
            "recovery_log": [],  # 自动恢复的操作记录
        }
        self.hive["bees"][task_id] = bee
        self.save()
        logger.info(f"注册工蜂: {task_id} - {description} (mission: {mission_id or 'legacy'})")
        return bee

    def unregister(self, task_id: str):
        if task_id in self.hive["bees"]:
            del self.hive["bees"][task_id]
            self.save()
            logger.info(f"注销工蜂: {task_id}")

    # ===== 启动 =====

    def launch(self, task_id: str, headless: bool = True) -> Optional[int]:
        if task_id not in self.hive["bees"]:
            logger.error(f"工蜂未注册: {task_id}")
            return None

        # 若用户开启了浏览器可视化，强制非无头
        cfg_path = os.path.join(self.project_root, "data", "config.json")
        if os.path.exists(cfg_path):
            try:
                with open(cfg_path, "r", encoding="utf-8") as f:
                    user_cfg = json.load(f)
                if user_cfg.get("browser_visible", False):
                    headless = False
            except Exception:
                pass

        bee = self.hive["bees"][task_id]
        task_json_abs = os.path.join(self.project_root, bee["task_json"])
        log_file = os.path.join(
            self.project_root,
            "tasks", bee["platform"], f"{task_id}.log"
        )
        os.makedirs(os.path.dirname(log_file), exist_ok=True)

        cmd = [
            sys.executable,
            os.path.join(self.project_root, "scripts", "common", "runner.py"),
            task_json_abs,
        ]
        if headless:
            cmd.append("--headless")

        # 日志追加模式（重启后不覆盖之前的日志）
        log_f = open(log_file, "a")
        proc = subprocess.Popen(
            cmd,
            stdout=log_f,
            stderr=subprocess.STDOUT,
            cwd=self.project_root,
            start_new_session=True,
        )

        bee["status"] = BeeStatus.RUNNING
        bee["pid"] = proc.pid
        bee["log_file"] = os.path.relpath(log_file, self.project_root)
        bee["started_at"] = datetime.now().isoformat()
        bee["health_issues"] = []
        bee["restart_count"] = bee.get("restart_count", 0)
        self.save()

        logger.info(f"启动工蜂: {task_id} (PID {proc.pid})")
        return proc.pid

    def stop(self, task_id: str):
        bee = self.hive["bees"].get(task_id)
        if not bee:
            return
        pid = bee.get("pid")
        if pid:
            try:
                os.kill(pid, 15)
                bee["status"] = BeeStatus.PAUSED
            except ProcessLookupError:
                bee["status"] = BeeStatus.DEAD
        self.save()

    def pause(self, task_id: str):
        """用户暂停单个工蜂：杀进程 + 标记 user_paused，巡检不会自动恢复。"""
        bee = self.hive["bees"].get(task_id)
        if not bee:
            logger.error(f"工蜂未注册: {task_id}")
            return
        pid = bee.get("pid")
        if pid:
            try:
                os.kill(pid, 15)
            except ProcessLookupError:
                pass
        bee["status"] = BeeStatus.PAUSED
        bee["user_paused"] = True
        bee["pid"] = None
        self._log_recovery(bee, f"{task_id}: 用户手动暂停")
        self.save()
        logger.info(f"暂停工蜂: {task_id}")

    def resume(self, task_id: str, headless: bool = True):
        """用户恢复单个工蜂：清除 user_paused 标记，重置失败 subtask，重新启动。"""
        bee = self.hive["bees"].get(task_id)
        if not bee:
            logger.error(f"工蜂未注册: {task_id}")
            return
        if not bee.get("user_paused"):
            logger.warning(f"工蜂 {task_id} 未被用户暂停，无需恢复")
            return
        bee["user_paused"] = False
        bee["restart_count"] = 0  # 重置重启计数
        bee["health_issues"] = []
        self._reset_failed_subtasks(bee)
        self._clear_rate_limit_marker(bee)
        new_pid = self.launch(task_id, headless=headless)
        self._log_recovery(bee, f"{task_id}: 用户手动恢复 (PID {new_pid})")
        logger.info(f"恢复工蜂: {task_id} (PID {new_pid})")

    # ===== 健康检查 + 自动恢复 =====

    def health_check(self, auto_recover: bool = True) -> dict:
        """巡检所有工蜂。auto_recover=True 时自动修复问题。"""
        report = {
            "check_time": datetime.now().isoformat(),
            "total": len(self.hive["bees"]),
            "summary": {},
            "actions_taken": [],
        }

        # 状态统计
        for status in [BeeStatus.RUNNING, BeeStatus.COMPLETED, BeeStatus.PAUSED,
                       BeeStatus.FAILED, BeeStatus.DEAD, BeeStatus.PENDING]:
            report["summary"][status] = 0

        for task_id, bee in list(self.hive["bees"].items()):
            status = self._check_bee_health(bee)
            report["summary"][status] = report["summary"].get(status, 0) + 1

            # 自动恢复
            if auto_recover:
                action = self._auto_recover(bee)
                if action:
                    report["actions_taken"].append(action)

        self.save()
        return report

    def _check_bee_health(self, bee: dict) -> str:
        """检查单只工蜂健康状态。"""
        issues = []
        status = bee.get("status", "unknown")
        bee["last_check_at"] = datetime.now().isoformat()

        # 已完成的工蜂
        if status == BeeStatus.COMPLETED:
            bee["health_issues"] = []
            return status

        # 已失败的工蜂：记录原因
        if status == BeeStatus.FAILED:
            task_path = os.path.join(self.project_root, bee.get("task_json", ""))
            if os.path.exists(task_path):
                with open(task_path, "r", encoding="utf-8") as f:
                    task = json.load(f)
                # 找出哪个 subtask 失败了
                failed_sts = [s for s in task.get("subtasks", []) if s.get("status") == "failed"]
                for st in failed_sts:
                    issues.append(f"subtask {st['id']} 失败: {st.get('error', '未知')}")
            bee["health_issues"] = issues
            return status

        # 运行中的工蜂：检查进程
        if status == BeeStatus.RUNNING:
            pid = bee.get("pid")
            if pid and not self._is_alive(pid):
                # 进程不在了，先看 task JSON 是否已完成
                task_path = os.path.join(self.project_root, bee.get("task_json", ""))
                if os.path.exists(task_path):
                    try:
                        with open(task_path, "r", encoding="utf-8") as f:
                            task = json.load(f)
                        task_status = task.get("status")
                        if task_status == "completed":
                            bee["status"] = BeeStatus.COMPLETED
                            bee["finished_at"] = task.get("updated_at")
                            bee["health_issues"] = []
                            return BeeStatus.COMPLETED
                        if task_status in ("paused", "failed"):
                            bee["status"] = BeeStatus.PAUSED if task_status == "paused" else BeeStatus.FAILED
                            bee["health_issues"] = []
                            self._sync_progress(bee)
                            return bee["status"]
                    except Exception:
                        pass
                issues.append(f"进程 PID {pid} 已死")
                bee["status"] = BeeStatus.DEAD
                bee["health_issues"] = issues
                return BeeStatus.DEAD

            # 检查日志活跃度（爬虫）或输出文件活跃度（自动化）
            bee_type = bee.get("type", "crawler")
            active_file = None
            active_file_label = "日志"

            if bee_type == "automation":
                # 自动化任务：检查操作日志（JSONL）的修改时间
                task_path = os.path.join(self.project_root, bee.get("task_json", ""))
                if os.path.exists(task_path):
                    try:
                        with open(task_path, "r", encoding="utf-8") as f:
                            task = json.load(f)
                        for st in task.get("subtasks", []):
                            out_file = st.get("output_file", "")
                            if out_file:
                                out_path = os.path.join(self.project_root, out_file)
                                if os.path.exists(out_path):
                                    active_file = out_path
                                    active_file_label = "操作日志"
                                    break
                    except Exception:
                        pass

            if not active_file:
                active_file = os.path.join(self.project_root, bee.get("log_file", ""))

            if os.path.exists(active_file):
                mod_time = os.path.getmtime(active_file)
                minutes_idle = (time.time() - mod_time) / 60
                if minutes_idle > 30:
                    issues.append(f"{active_file_label} {minutes_idle:.0f} 分钟无更新")
                bee["log_last_activity"] = datetime.fromtimestamp(mod_time).isoformat()

            # 同步 task JSON 的实际进度
            self._sync_progress(bee)

        # 暂停的工蜂：读取暂停原因
        if status == BeeStatus.PAUSED:
            task_path = os.path.join(self.project_root, bee.get("task_json", ""))
            if os.path.exists(task_path):
                with open(task_path, "r", encoding="utf-8") as f:
                    task = json.load(f)
                failed_sts = [s for s in task.get("subtasks", []) if s.get("status") == "failed"]
                errors = [s.get("error", "") for s in failed_sts]
                if any("登录过期" in e for e in errors):
                    issues.append("登录过期")
                elif any("限流" in e for e in errors):
                    issues.append("限流")
                else:
                    issues.append("未知原因暂停")
                self._sync_progress(bee)

        bee["health_issues"] = issues
        return bee.get("status", "unknown")

    def _sync_progress(self, bee: dict):
        """从 task JSON 同步进度到 bee。"""
        task_path = os.path.join(self.project_root, bee.get("task_json", ""))
        if not os.path.exists(task_path):
            return
        try:
            with open(task_path, "r", encoding="utf-8") as f:
                task = json.load(f)
            bee["last_progress"] = task.get("progress", {})

            # 如果 task JSON 说完成了，更新 bee
            if task.get("status") == "completed":
                bee["status"] = BeeStatus.COMPLETED
                bee["finished_at"] = task.get("updated_at")
        except Exception:
            pass

    def _auto_recover(self, bee: dict) -> Optional[str]:
        """自动恢复工蜂。返回执行的操作描述，None 表示无需恢复。"""
        task_id = bee.get("task_id") or bee.get("bee_id")
        if not task_id:
            return None  # 无任务，无需恢复
        status = bee.get("status")
        restart_count = bee.get("restart_count", 0)
        bee_type = bee.get("type", "crawler")

        # 用户手动暂停的工蜂，巡检不自动恢复
        if bee.get("user_paused"):
            return None

        # 检查是否存在状态不一致（退出码 4），自动化任务永不自动恢复
        has_state_mismatch = self._check_state_mismatch(bee)
        if has_state_mismatch and bee_type == "automation":
            action = f"{task_id}: [NEEDS_HUMAN] 状态不一致，停止自动恢复"
            bee["status"] = BeeStatus.FAILED
            bee["health_issues"].append("状态不一致，需人工介入")
            self._log_recovery(bee, action)
            return action

        # 1. 进程死了 → 自动重启
        if status == BeeStatus.DEAD:
            if restart_count >= self.MAX_RESTARTS:
                action = f"{task_id}: 已重启 {restart_count} 次，不再自动重启，标记为 FAILED"
                bee["status"] = BeeStatus.FAILED
                bee["health_issues"].append(f"超过最大重启次数 ({self.MAX_RESTARTS})")
                self._log_recovery(bee, action)
                return action

            # 重置 task JSON 中 failed 的 subtask 为 pending（让 runner 重试）
            self._reset_failed_subtasks(bee)

            new_pid = self.launch(task_id)
            bee["restart_count"] = restart_count + 1
            action = f"{task_id}: 进程已死，自动重启 (第 {bee['restart_count']} 次, PID {new_pid})"
            self._log_recovery(bee, action)
            return action

        # 2. 暂停了 → 检查原因，尝试自动恢复
        if status == BeeStatus.PAUSED:
            issues = bee.get("health_issues", [])

            if any("登录过期" in i for i in issues):
                # 尝试用下一个账号重启
                if self._try_switch_account(bee):
                    self._reset_failed_subtasks(bee)
                    new_pid = self.launch(task_id)
                    bee["restart_count"] = restart_count + 1
                    action = f"{task_id}: 登录过期，切换账号并重启 (PID {new_pid})"
                    self._log_recovery(bee, action)
                    return action
                else:
                    action = f"{task_id}: 登录过期且无可用账号，等待蜂王用 MCP Playwright 重新登录"
                    self._log_recovery(bee, action)
                    return action

            if any("限流" in i for i in issues):
                # 限流：检查冷却期（默认 5 分钟）
                if self._check_rate_limit_cooldown(bee, cooldown_minutes=5):
                    self._reset_failed_subtasks(bee)
                    self._clear_rate_limit_marker(bee)
                    new_pid = self.launch(task_id)
                    bee["restart_count"] = restart_count + 1
                    action = f"{task_id}: 限流冷却结束，自动重启 (PID {new_pid})"
                    self._log_recovery(bee, action)
                    return action
                else:
                    action = f"{task_id}: 限流中，等待冷却"
                    return action

            # 其他暂停原因，尝试重启
            if restart_count < self.MAX_RESTARTS:
                self._reset_failed_subtasks(bee)
                new_pid = self.launch(task_id)
                bee["restart_count"] = restart_count + 1
                action = f"{task_id}: 原因不明暂停，自动重启 (PID {new_pid})"
                self._log_recovery(bee, action)
                return action

        # 3. 失败了 → 重置 subtask 重试一次
        if status == BeeStatus.FAILED:
            if restart_count < 3:
                self._reset_failed_subtasks(bee)
                new_pid = self.launch(task_id)
                bee["restart_count"] = restart_count + 1
                action = f"{task_id}: 自动重试失败任务 (第 {bee['restart_count']} 次, PID {new_pid})"
                self._log_recovery(bee, action)
                return action

        return None

    def _check_state_mismatch(self, bee: dict) -> bool:
        """检查 task JSON 中是否有 subtask 因状态不一致（退出码 4）而失败。"""
        task_path = os.path.join(self.project_root, bee.get("task_json", ""))
        if not os.path.exists(task_path):
            return False
        try:
            with open(task_path, "r", encoding="utf-8") as f:
                task = json.load(f)
            for st in task.get("subtasks", []):
                if st.get("status") == "failed" and st.get("error", "").startswith("状态不一致"):
                    return True
        except Exception:
            pass
        return False

    def _reset_failed_subtasks(self, bee: dict):
        """重置 task JSON 中 failed 的 subtask 为 pending，让 runner 可以重试。"""
        task_path = os.path.join(self.project_root, bee.get("task_json", ""))
        if not os.path.exists(task_path):
            return
        try:
            with open(task_path, "r", encoding="utf-8") as f:
                task = json.load(f)
            changed = False
            for st in task.get("subtasks", []):
                if st.get("status") == "failed":
                    st["status"] = "pending"
                    st["error"] = None
                    changed = True
            if changed:
                task["status"] = "running"
                task["progress"]["failed"] = 0
                tmp_path = task_path + ".tmp"
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(task, f, ensure_ascii=False, indent=2)
                os.replace(tmp_path, task_path)
        except Exception as e:
            logger.error(f"重置 subtask 失败: {e}")

    def _try_switch_account(self, bee: dict) -> bool:
        """尝试切换 task JSON 中的账号。"""
        task_path = os.path.join(self.project_root, bee.get("task_json", ""))
        account_csv = bee.get("account_csv", "")

        if not account_csv or not os.path.exists(
            os.path.join(self.project_root, account_csv)
        ):
            return False

        # 读取账号 CSV，找一个 active 的
        import csv as csv_mod
        with open(os.path.join(self.project_root, account_csv), "r", encoding="utf-8-sig") as f:
            accounts = list(csv_mod.DictReader(f))

        active_accounts = [a for a in accounts if a.get("status") == "active"]
        if not active_accounts:
            return False

        # 更新 task JSON 的 cookie_path 为下一个可用账号
        try:
            with open(task_path, "r", encoding="utf-8") as f:
                task = json.load(f)
            current_cookie = task.get("cookie_path", "")
            next_account = None
            for i, acc in enumerate(active_accounts):
                if acc.get("cookie_path") == current_cookie:
                    next_account = active_accounts[(i + 1) % len(active_accounts)]
                    break
            if not next_account:
                next_account = active_accounts[0]

            task["cookie_path"] = next_account.get("cookie_path", "")
            tmp_path = task_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(task, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, task_path)
            return True
        except Exception:
            return False

    def _log_recovery(self, bee: dict, action: str):
        """记录恢复操作。"""
        log = bee.get("recovery_log", [])
        log.append({
            "time": datetime.now().isoformat(),
            "action": action,
        })
        bee["recovery_log"] = log[-20:]  # 保留最近20条
        logger.info(f"自动恢复: {action}")

    def _is_alive(self, pid: int) -> bool:
        try:
            os.kill(pid, 0)
            return True
        except (ProcessLookupError, PermissionError):
            return False

    def _check_rate_limit_cooldown(self, bee: dict, cooldown_minutes: int = 5) -> bool:
        """检查限流冷却是否已过。读取 task JSON 中的 rate_limited_at 判断。"""
        task_path = os.path.join(self.project_root, bee.get("task_json", ""))
        if not os.path.exists(task_path):
            return True  # 没有标记，可以重启

        try:
            with open(task_path, "r", encoding="utf-8") as f:
                task = json.load(f)
            rate_limited_at = task.get("rate_limited_at")
            if not rate_limited_at:
                return True  # 没有标记

            limited_time = datetime.fromisoformat(rate_limited_at)
            elapsed = (datetime.now() - limited_time).total_seconds() / 60
            return elapsed >= cooldown_minutes
        except Exception:
            return True

    def _clear_rate_limit_marker(self, bee: dict):
        """清除 task JSON 中的 rate_limited_at 标记。"""
        task_path = os.path.join(self.project_root, bee.get("task_json", ""))
        if not os.path.exists(task_path):
            return
        try:
            with open(task_path, "r", encoding="utf-8") as f:
                task = json.load(f)
            if "rate_limited_at" in task:
                del task["rate_limited_at"]
                tmp_path = task_path + ".tmp"
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(task, f, ensure_ascii=False, indent=2)
                os.replace(tmp_path, task_path)
        except Exception:
            pass

    # ===== 查询 =====

    def get_bee(self, task_id: str) -> Optional[dict]:
        return self.hive["bees"].get(task_id)

    def list_bees(self, status: Optional[str] = None) -> List[dict]:
        bees = list(self.hive["bees"].values())
        if status:
            bees = [b for b in bees if b.get("status") == status]
        return bees

    def get_bee_log(self, task_id: str, tail: int = 50) -> str:
        bee = self.hive["bees"].get(task_id)
        if not bee or not bee.get("log_file"):
            return "无日志"
        log_path = os.path.join(self.project_root, bee["log_file"])
        if not os.path.exists(log_path):
            return "日志文件不存在"
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        return "".join(lines[-tail:])

    def report_text(self) -> str:
        """人类可读的巡检报告，按 mission 分组。"""
        check = self.health_check()
        lines = [
            f"=== 蜂群巡检 ({check['check_time']}) ===",
            f"工蜂: {check['total']} 只",
            "",
        ]

        # 按 mission_id 分组
        missions: Dict[str, list] = {}
        legacy_bees = []
        for task_id, bee in self.hive["bees"].items():
            mid = bee.get("mission_id", "")
            if mid:
                missions.setdefault(mid, []).append(bee)
            else:
                legacy_bees.append(bee)

        # 渲染每个 mission
        for mid, bees in sorted(missions.items()):
            lines.append(f"📋 {mid} ({len(bees)} 只工蜂)")
            for bee in bees:
                self._report_bee_line(bee, lines, indent="  ")
            lines.append("")

        # 渲染无 mission 的旧工蜂
        if legacy_bees:
            lines.append("📋 未分组")
            for bee in legacy_bees:
                self._report_bee_line(bee, lines, indent="  ")

        if check["actions_taken"]:
            lines.append("")
            lines.append("自动恢复操作:")
            for a in check["actions_taken"]:
                lines.append(f"  → {a}")

        return "\n".join(lines)

    def _report_bee_line(self, bee: dict, lines: list, indent: str = "  "):
        s = bee.get("status", "?")
        task_id = bee.get("task_id", "?")
        bee_type = bee.get("type", "crawler")
        pid = bee.get("pid")
        prog = bee.get("last_progress") or {}
        issues = bee.get("health_issues", [])
        restarts = bee.get("restart_count", 0)

        icon = {"completed": "✅", "running": "▶", "paused": "⏸",
                "dead": "💀", "failed": "✗", "pending": "⏳"}.get(s, "?")

        type_label = "🤖" if bee_type == "automation" else "🕷"
        line = f"{indent}{type_label} {icon} {task_id} | {s}"
        if pid: line += f" | PID {pid}"
        if prog:
            c, t = prog.get("completed",0), prog.get("total",0)
            if bee_type == "automation":
                ops_ok = prog.get("ops_succeeded", 0)
                ops_fail = prog.get("ops_failed", 0)
                line += f" | {c}/{t} subtasks | {ops_ok}✓ {ops_fail}✗ ops"
            else:
                r = prog.get("rows_total", 0)
                line += f" | {c}/{t} subtasks | {r} rows"
        if restarts: line += f" | 重启{restarts}次"
        if bee.get("user_paused"): line += " | 用户暂停"
        lines.append(line)

        for issue in issues:
            lines.append(f"{indent}   ↳ {issue}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="蜂群管理器")
    parser.add_argument("command", choices=["check", "list", "log", "launch", "stop", "pause", "resume", "recover"])
    parser.add_argument("--task-id", help="工蜂 task_id")
    parser.add_argument("--task-json", help="task JSON 路径")
    parser.add_argument("--description", help="任务描述")
    parser.add_argument("--platform", help="平台")
    parser.add_argument("--account-csv", help="账号 CSV 路径")
    parser.add_argument("--mission-id", help="大任务 ID", default="")
    parser.add_argument("--type", help="任务类型: crawler | automation", default="crawler")
    parser.add_argument("--tail", type=int, default=50, help="日志行数")
    args = parser.parse_args()

    root = os.getcwd()
    while not os.path.exists(os.path.join(root, "CLAUDE.md")) and root != "/":
        root = os.path.dirname(root)

    hive = HiveManager(root)

    if args.command == "check":
        print(hive.report_text())

    elif args.command == "list":
        for bee in hive.list_bees():
            print(f"  {bee['task_id']}\t{bee['status']}\t{bee['description']}")

    elif args.command == "log":
        if not args.task_id:
            print("需要 --task-id"); sys.exit(2)
        print(hive.get_bee_log(args.task_id, tail=args.tail))

    elif args.command == "launch":
        if not args.task_id or not args.task_json:
            print("需要 --task-id 和 --task-json"); sys.exit(2)
        hive.register(
            task_id=args.task_id,
            task_json=args.task_json,
            description=args.description or "",
            platform=args.platform or "unknown",
            account_csv=args.account_csv or "",
            mission_id=args.mission_id or "",
            task_type=args.type or "crawler",
        )
        hive.launch(args.task_id)

    elif args.command == "stop":
        if not args.task_id:
            print("需要 --task-id"); sys.exit(2)
        hive.stop(args.task_id)

    elif args.command == "pause":
        if not args.task_id:
            print("需要 --task-id"); sys.exit(2)
        hive.pause(args.task_id)

    elif args.command == "resume":
        if not args.task_id:
            print("需要 --task-id"); sys.exit(2)
        hive.resume(args.task_id)

    elif args.command == "recover":
        # 手动触发恢复（不自动恢复的 fallback）
        hive.health_check(auto_recover=True)
        print(hive.report_text())


if __name__ == "__main__":
    main()
