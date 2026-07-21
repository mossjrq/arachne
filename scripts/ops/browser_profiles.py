"""
Browser Profile Manager — operates on hive.json (single source of truth).

Each account is a bee in hive.json. Platforms are stored as lightweight metadata.
This module keeps the old two-level API (Platform → Account) for backward compat.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
HIVE_PATH = PROJECT_ROOT / "data" / "hive.json"
TOKENS_PATH = PROJECT_ROOT / "data" / "vnc_tokens.json"
COOKIES_DIR = PROJECT_ROOT / "cookies"

DISPLAY_BASE = 100
VNC_PORT_BASE = 5901
CDP_PORT_BASE = 9300


# ─── Hive helpers ─────────────────────────────────────────────

def _load_hive() -> dict:
    if HIVE_PATH.exists():
        return json.loads(HIVE_PATH.read_text())
    return {
        "version": 3,
        "last_check": None,
        "bees": {},
        "platforms": [],
        "next_display": DISPLAY_BASE,
        "next_vnc_port": VNC_PORT_BASE,
        "next_cdp_port": CDP_PORT_BASE,
    }


def _save_hive(hive: dict):
    HIVE_PATH.parent.mkdir(parents=True, exist_ok=True)
    HIVE_PATH.write_text(json.dumps(hive, ensure_ascii=False, indent=2))


def _find_platform_meta(hive: dict, platform_id: str) -> dict | None:
    return next((p for p in hive.get("platforms", []) if p["id"] == platform_id), None)


def _find_bee(hive: dict, platform_id: str, account_id: str) -> dict | None:
    for bee in hive.get("bees", {}).values():
        if bee.get("platform") == platform_id and bee.get("account_id") == account_id:
            return bee
    return None


def _bees_to_platforms(hive: dict) -> list[dict]:
    """Build the old Platform→Account view from hive.json."""
    plat_map = {p["id"]: dict(p, accounts=[]) for p in hive.get("platforms", [])}
    for bee in hive.get("bees", {}).values():
        plat_id = bee.get("platform", "")
        if plat_id not in plat_map:
            plat_map[plat_id] = {
                "id": plat_id,
                "name": bee.get("platform_name", plat_id),
                "url": bee.get("platform_url", ""),
                "accounts": [],
            }
        plat_map[plat_id]["accounts"].append({
            "id": bee.get("account_id", ""),
            "name": bee.get("account_name", ""),
            "status": bee.get("browser_status", "stopped"),
            "display": bee.get("display"),
            "vnc_port": bee.get("vnc_port"),
            "cdp_port": bee.get("cdp_port"),
            "pids": bee.get("pids", {}),
            "created_at": bee.get("created_at", ""),
        })
    return list(plat_map.values())


def _bee_to_account(bee: dict) -> dict:
    """Convert a bee dict back to the old account shape."""
    return {
        "id": bee.get("account_id", ""),
        "name": bee.get("account_name", ""),
        "status": bee.get("browser_status", "stopped"),
        "display": bee.get("display"),
        "vnc_port": bee.get("vnc_port"),
        "cdp_port": bee.get("cdp_port"),
        "pids": bee.get("pids", {}),
        "created_at": bee.get("created_at", ""),
    }


def _stop_bee(bee: dict):
    pids = bee.get("pids", {})
    for name in ["browser", "x11vnc", "xvfb"]:
        pid = pids.get(name)
        if pid and _pid_alive(pid):
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
    time.sleep(0.3)
    for name in ["browser", "x11vnc", "xvfb"]:
        pid = pids.get(name)
        if pid and _pid_alive(pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    bee["browser_status"] = "stopped"
    bee["pids"] = {}
    bee["pid"] = None
    bee["display"] = None
    bee["vnc_port"] = None
    bee["cdp_port"] = None


# ─── Tokens ───────────────────────────────────────────────────

def _load_tokens() -> dict:
    if not TOKENS_PATH.exists():
        return {}
    tokens = {}
    for line in TOKENS_PATH.read_text().strip().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            tok, target = line.split(": ", 1)
            host, port = target.rsplit(":", 1)
            tokens[tok.strip()] = [host, port]
        except ValueError:
            continue
    return tokens


def _save_tokens(tokens: dict):
    TOKENS_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{tok}: {vals[0]}:{vals[1]}" for tok, vals in tokens.items()]
    TOKENS_PATH.write_text("\n".join(lines) + "\n" if lines else "")


def _update_tokens_from_hive(hive: dict):
    tokens = {}
    for bee in hive.get("bees", {}).values():
        if bee.get("browser_status") == "running" and bee.get("vnc_port"):
            tokens[bee["account_id"]] = ["127.0.0.1", str(bee["vnc_port"])]
    _save_tokens(tokens)


# ─── Process helpers ──────────────────────────────────────────

def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError, OSError):
        return False


def _sync_statuses(hive: dict) -> bool:
    """Mark bees as stopped if their processes died."""
    changed = False
    for bee in hive.get("bees", {}).values():
        if bee.get("browser_status") == "running":
            pids = bee.get("pids", {})
            alive = any(_pid_alive(pid) for pid in pids.values() if pid)
            if not alive and pids:
                bee["browser_status"] = "stopped"
                bee["pids"] = {}
                bee["pid"] = None
                changed = True
    return changed


# ─── Platform CRUD ────────────────────────────────────────────

def list_platforms() -> list[dict]:
    hive = _load_hive()
    if _sync_statuses(hive):
        _save_hive(hive)
        _update_tokens_from_hive(hive)
    return _bees_to_platforms(hive)


def create_platform(name: str, url: str) -> dict:
    hive = _load_hive()
    platform_id = url.replace("https://", "").replace("http://", "").split("/")[0].replace(".", "_").replace(":", "_")
    existing = {p["id"] for p in hive.get("platforms", [])}
    base = platform_id
    c = 1
    while platform_id in existing:
        platform_id = f"{base}_{c}"
        c += 1

    platform = {
        "id": platform_id,
        "name": name,
        "url": url,
    }
    hive.setdefault("platforms", []).append(platform)
    _save_hive(hive)
    return platform


def update_platform(platform_id: str, name: str = None, url: str = None) -> dict | None:
    hive = _load_hive()
    for p in hive.get("platforms", []):
        if p["id"] == platform_id:
            if name is not None:
                p["name"] = name
            if url is not None:
                p["url"] = url
                # Also update bees under this platform
                for bee in hive.get("bees", {}).values():
                    if bee.get("platform") == platform_id:
                        bee["platform_url"] = url
            _save_hive(hive)
            return p
    return None


def delete_platform(platform_id: str) -> bool:
    hive = _load_hive()
    platforms = hive.get("platforms", [])
    target = next((p for p in platforms if p["id"] == platform_id), None)
    if not target:
        return False

    # Stop and remove all bees for this platform
    for bee_id in list(hive.get("bees", {}).keys()):
        bee = hive["bees"][bee_id]
        if bee.get("platform") == platform_id:
            if bee.get("browser_status") == "running":
                _stop_bee(bee)
            del hive["bees"][bee_id]

    hive["platforms"] = [p for p in platforms if p["id"] != platform_id]

    cookie_dir = COOKIES_DIR / platform_id
    if cookie_dir.exists():
        shutil.rmtree(cookie_dir, ignore_errors=True)

    _save_hive(hive)
    _update_tokens_from_hive(hive)
    return True


# ─── Account CRUD ─────────────────────────────────────────────

def create_account(platform_id: str, name: str) -> dict | None:
    hive = _load_hive()
    platform = _find_platform_meta(hive, platform_id)
    if not platform:
        return None

    account_id = f"{platform_id}_{name.replace(' ', '_').lower()}"
    existing = {b.get("account_id") for b in hive.get("bees", {}).values() if b.get("platform") == platform_id}
    base = account_id
    c = 1
    while account_id in existing:
        account_id = f"{base}_{c}"
        c += 1

    bee_id = account_id
    bee = {
        "bee_id": bee_id,
        "platform": platform_id,
        "platform_name": platform.get("name", platform_id),
        "account_id": account_id,
        "account_name": name,
        "browser_status": "stopped",
        "login_status": "unknown",
        "current_task": None,
        "pids": {},
        "display": None,
        "vnc_port": None,
        "cdp_port": None,
        "platform_url": platform.get("url", ""),
        "created_at": datetime.now().isoformat(),
        "last_check_at": None,
        "health_issues": [],
        "recovery_log": [],
        "last_url": "",
    }
    hive.setdefault("bees", {})[bee_id] = bee
    _save_hive(hive)
    return _bee_to_account(bee)


def update_account(platform_id: str, account_id: str, name: str = None) -> dict | None:
    hive = _load_hive()
    bee = _find_bee(hive, platform_id, account_id)
    if not bee:
        return None
    if name is not None:
        bee["account_name"] = name
    _save_hive(hive)
    return _bee_to_account(bee)


def delete_account(platform_id: str, account_id: str) -> bool:
    hive = _load_hive()
    bee = _find_bee(hive, platform_id, account_id)
    if not bee:
        return False
    if bee.get("browser_status") == "running":
        _stop_bee(bee)

    cookie_dir = COOKIES_DIR / platform_id / account_id
    if cookie_dir.exists():
        shutil.rmtree(cookie_dir, ignore_errors=True)

    for bee_id, b in list(hive.get("bees", {}).items()):
        if b.get("platform") == platform_id and b.get("account_id") == account_id:
            del hive["bees"][bee_id]
            break

    _save_hive(hive)
    _update_tokens_from_hive(hive)
    return True


# ─── Start / Stop ─────────────────────────────────────────────

def start_account(platform_id: str, account_id: str) -> dict | None:
    hive = _load_hive()
    bee = _find_bee(hive, platform_id, account_id)
    if not bee:
        return None
    if bee.get("browser_status") == "running":
        return _bee_to_account(bee)

    platform = _find_platform_meta(hive, platform_id)
    platform_url = platform.get("url", "") if platform else bee.get("platform_url", "")

    display_num = hive.get("next_display", DISPLAY_BASE)
    vnc_port = hive.get("next_vnc_port", VNC_PORT_BASE)
    cdp_port = hive.get("next_cdp_port", CDP_PORT_BASE)
    hive["next_display"] = display_num + 1
    hive["next_vnc_port"] = vnc_port + 1
    hive["next_cdp_port"] = cdp_port + 1

    bee["display"] = display_num
    bee["vnc_port"] = vnc_port
    bee["cdp_port"] = cdp_port
    bee["browser_status"] = "running"
    bee["pids"] = {}
    bee["platform_url"] = platform_url

    cookie_dir = COOKIES_DIR / platform_id / account_id / "browser_profile"
    cookie_dir.mkdir(parents=True, exist_ok=True)

    # 1. Xvfb
    xvfb = subprocess.Popen(
        ["Xvfb", f":{display_num}", "-screen", "0", "1366x768x24", "-ac"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    bee["pids"]["xvfb"] = xvfb.pid
    time.sleep(0.5)

    # 2. x11vnc
    x11vnc = subprocess.Popen(
        ["x11vnc", "-display", f":{display_num}", "-forever", "-nopw",
         "-listen", "127.0.0.1", "-rfbport", str(vnc_port),
         "-shared", "-quiet", "-noncache"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    bee["pids"]["x11vnc"] = x11vnc.pid
    time.sleep(0.3)

    # 3. Playwright browser with CDP
    env = os.environ.copy()
    env["DISPLAY"] = f":{display_num}"
    browser_proc = subprocess.Popen(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "ops" / "launch_browser.py"),
         account_id, platform_url, str(cookie_dir), str(cdp_port)],
        env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    bee["pids"]["browser"] = browser_proc.pid
    bee["pid"] = browser_proc.pid

    _save_hive(hive)
    _update_tokens_from_hive(hive)
    return _bee_to_account(bee)


def stop_account(platform_id: str, account_id: str) -> dict | None:
    hive = _load_hive()
    bee = _find_bee(hive, platform_id, account_id)
    if not bee:
        return None
    if bee.get("browser_status") != "running":
        return _bee_to_account(bee)
    _stop_bee(bee)
    _save_hive(hive)
    _update_tokens_from_hive(hive)
    return _bee_to_account(bee)
