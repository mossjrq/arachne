"""
Arachne 调度器 — 常驻后台进程

替代 crontab + shell 脚本，统一管理两套自动化：
  - 巡检：每 10 分钟运行 prompts/inspect.md
  - 自省：每天 00:10 运行 prompts/reflect.md

用法：
    python scripts/ops/scheduler.py           # 前台运行
    python scripts/ops/scheduler.py --once inspect   # 立刻触发一次巡检（手动）
    python scripts/ops/scheduler.py --once reflect   # 立刻触发一次自省（手动）
"""
import asyncio
import fcntl
import json
import os
import signal
import sys
import time
import argparse
from datetime import datetime, timedelta, time as dt_time
from pathlib import Path
from typing import Optional

# ─── 路径 ───────────────────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
CLAUDE_BIN = os.environ.get("CLAUDE_BIN", "claude")

# ─── 调度配置（从 config.json 读取，可被前端修改）───────────────────────────

def _load_schedule_config() -> dict:
    """读取调度频率配置，用户可通过前端 Configuration 修改。"""
    p = PROJECT_ROOT / "data" / "config.json"
    if p.exists():
        try:
            cfg = json.loads(p.read_text(encoding="utf-8"))
            return cfg
        except Exception:
            pass
    return {}


def _get_inspect_interval_sec() -> int:
    cfg = _load_schedule_config()
    # 前端保存的是分钟，转为秒
    return max(60, cfg.get("inspect_interval_min", 10) * 60)


def _get_reflect_mode() -> str:
    cfg = _load_schedule_config()
    return cfg.get("reflect_mode", "daily")


def _get_reflect_interval_sec() -> int:
    cfg = _load_schedule_config()
    return max(60, cfg.get("reflect_interval_min", 60) * 60)


def _get_reflect_time() -> dt_time:
    cfg = _load_schedule_config()
    t = cfg.get("reflect_time", "00:10")
    try:
        hour, minute = map(int, t.split(":"))
        return dt_time(hour, minute)
    except Exception:
        return dt_time(0, 10)

JOBS = {
    "inspect": {
        "prompt":    "prompts/inspect.md",
        "budget":    2.0,
        "log_dir":   "logs/inspect",
        "lock_file": "/tmp/arachne_inspect.lock",
        "keep_days": 7,
    },
    "reflect": {
        "prompt":    "prompts/reflect.md",
        "budget":    5.0,
        "log_dir":   "logs/reflect",
        "lock_file": "/tmp/arachne_reflect.lock",
        "keep_days": 30,
    },
}

# ─── 核心：运行一次 Claude ────────────────────────────────────────────────────

def _load_config() -> dict:
    """每次 job 前重新读，用户可能已通过 web UI 更新。"""
    p = PROJECT_ROOT / "data" / "config.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


async def run_job(name: str) -> bool:
    """
    触发一次无头 Claude Code。
    返回 True=成功启动，False=并发锁占用（跳过）。
    """
    user_cfg = _load_config()
    cfg = JOBS[name]
    lock_path = cfg["lock_file"]
    log_dir = PROJECT_ROOT / cfg["log_dir"]
    log_dir.mkdir(parents=True, exist_ok=True)

    # 日志文件名：巡检带时间戳，自省按天去重
    if name == "inspect":
        log_file = log_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    else:
        log_file = log_dir / f"{datetime.now().strftime('%Y%m%d')}.log"

    cron_log = log_dir / "cron.log"

    # 文件锁（等价于 shell 的 flock -n）
    try:
        lock_fd = open(lock_path, "w")
        fcntl.flock(lock_fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (IOError, OSError):
        _cron_log(cron_log, f"{name}: 上一次仍在运行，跳过")
        return False

    claude_bin = user_cfg.get("claude_bin") or CLAUDE_BIN
    env = dict(os.environ)
    h_key = user_cfg.get("headless_api_key")
    h_url = user_cfg.get("headless_base_url")
    h_model = user_cfg.get("headless_model")

    settings_args = []
    if h_key or h_url or h_model:
        settings_env = {}
        if h_key:
            env["ANTHROPIC_API_KEY"] = h_key
            env.pop("ANTHROPIC_AUTH_TOKEN", None)
            settings_env["ANTHROPIC_API_KEY"] = h_key
        if h_url:
            env["ANTHROPIC_BASE_URL"] = h_url
            settings_env["ANTHROPIC_BASE_URL"] = h_url
        if h_model:
            env["ANTHROPIC_MODEL"] = h_model
            env["ANTHROPIC_DEFAULT_SONNET_MODEL"] = h_model
            env["ANTHROPIC_DEFAULT_OPUS_MODEL"] = h_model
            env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] = h_model
            settings_env["ANTHROPIC_MODEL"] = h_model
        settings_json = json.dumps({"env": settings_env, "model": h_model or ""}, ensure_ascii=False)
        settings_args = ["--settings", settings_json]

    prompt_text = (PROJECT_ROOT / cfg["prompt"]).read_text(encoding="utf-8")

    try:
        with open(log_file, "a", encoding="utf-8") as lf:
            lf.write(f"=== {name} 开始 {datetime.now().isoformat()} ===\n")
            lf.flush()

            proc = await asyncio.create_subprocess_exec(
                claude_bin, "-p", prompt_text,
                "--dangerously-skip-permissions",
                "--output-format", "text",
                *settings_args,
                stdout=lf,
                stderr=lf,
                cwd=str(PROJECT_ROOT),
                env=env,
            )
            # 超时保护：巡检 15 分钟，自省 30 分钟
            timeout_sec = 900 if name == "inspect" else 1800
            try:
                await asyncio.wait_for(proc.wait(), timeout=timeout_sec)
                lf.write(f"=== {name} 结束 {datetime.now().isoformat()} exit={proc.returncode} ===\n")
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
                lf.write(f"=== {name} 超时终止 {datetime.now().isoformat()} ===\n")
                _cron_log(cron_log, f"{name}: 执行超时（>{timeout_sec}s），已强制终止")

        _cleanup_logs(log_dir, cfg["keep_days"])
        return True
    finally:
        fcntl.flock(lock_fd.fileno(), fcntl.LOCK_UN)
        lock_fd.close()


def _cron_log(path: Path, msg: str):
    ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"[{ts}] {msg}\n")


def _cleanup_logs(log_dir: Path, keep_days: int):
    cutoff = time.time() - keep_days * 86400
    for f in log_dir.glob("*.log"):
        if f.name == "cron.log":
            continue
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
        except OSError:
            pass


# ─── 调度循环 ─────────────────────────────────────────────────────────────────

async def inspect_loop():
    """按配置间隔触发巡检（默认 10 分钟，可前端修改）。"""
    while True:
        asyncio.create_task(run_job("inspect"))
        await asyncio.sleep(_get_inspect_interval_sec())


async def reflect_loop():
    """按配置频率触发自省：interval 模式按分钟间隔，daily 模式按固定时间点。"""
    while True:
        mode = _get_reflect_mode()
        if mode == "interval":
            # 间隔模式：直接触发后 sleep
            asyncio.create_task(run_job("reflect"))
            await asyncio.sleep(_get_reflect_interval_sec())
        else:
            # daily 模式：计算到下一个目标时间的等待
            now = datetime.now()
            target = datetime.combine(now.date(), _get_reflect_time())
            if now >= target:
                target += timedelta(days=1)
            wait = (target - now).total_seconds()
            await asyncio.sleep(wait)
            asyncio.create_task(run_job("reflect"))


# ─── 入口 ────────────────────────────────────────────────────────────────────

async def _async_main(once: Optional[str]):
    if once:
        # 手动单次触发
        ok = await run_job(once)
        sys.exit(0 if ok else 1)

    # 常驻模式：优雅退出
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _handle_signal():
        print("\n[scheduler] 收到退出信号，正在停止...")
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _handle_signal)

    print(f"[scheduler] 启动 (PROJECT_ROOT={PROJECT_ROOT})")
    print(f"[scheduler] 巡检: 每 {_get_inspect_interval_sec() // 60} 分钟")
    mode = _get_reflect_mode()
    if mode == "interval":
        print(f"[scheduler] 自省: 每 {_get_reflect_interval_sec() // 60} 分钟")
    else:
        print(f"[scheduler] 自省: 每天 {_get_reflect_time().strftime('%H:%M')}")

    # 立刻触发一次巡检
    asyncio.create_task(run_job("inspect"))

    await asyncio.gather(
        inspect_loop(),
        reflect_loop(),
        stop_event.wait(),
        return_exceptions=True,
    )


def main():
    parser = argparse.ArgumentParser(description="Arachne 调度器")
    parser.add_argument("--once", choices=["inspect", "reflect"],
                        help="立刻触发一次后退出（手动调试用）")
    args = parser.parse_args()
    asyncio.run(_async_main(args.once))


if __name__ == "__main__":
    main()
