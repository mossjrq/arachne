"""
Arachne Dashboard — FastAPI backend for the web dashboard.

Serves:
  - API endpoints at /api/*
  - Static frontend at /arachne/ (SPA fallback)

Run: python dashboard.py
"""

import asyncio
import csv
import json
import os
import platform as _platform
import re
import signal
import sqlite3
import subprocess
import time
import urllib.request
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel

# ─── Paths ────────────────────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "sessions.db"
CONFIG_PATH = DATA_DIR / "config.json"
HIVE_PATH = DATA_DIR / "hive.json"
VNC_TOKENS_PATH = DATA_DIR / "vnc_tokens.json"
TASKS_DIR = PROJECT_ROOT / "tasks"
RESULTS_DIR = PROJECT_ROOT / "results"
LOGS_DIR = PROJECT_ROOT / "logs"
ACCOUNTS_DIR = PROJECT_ROOT / "accounts"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
SCHEDULER_PATH = PROJECT_ROOT / "scripts" / "ops" / "scheduler.py"
LAUNCH_BROWSER_PATH = PROJECT_ROOT / "scripts" / "ops" / "launch_browser.py"
CLAUDE_SETTINGS_PATH = Path.home() / ".claude" / "settings.json"

PORT = 9080

# ─── DB helpers ───────────────────────────────────────────────────────────────


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


# ─── Config helpers ───────────────────────────────────────────────────────────


def _load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_config(cfg: dict):
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(CONFIG_PATH)


def _mask_config(cfg: dict) -> dict:
    """Return a copy with API keys masked and *_key_set booleans added."""
    out = dict(cfg)
    for key in list(out.keys()):
        if "key" in key.lower() and isinstance(out[key], str) and out[key]:
            raw = out[key]
            masked = "••••" + raw[-4:] if len(raw) >= 4 else "••••"
            out[key] = masked
            out[f"{key}_set"] = True
        elif "key" in key.lower():
            out[f"{key}_set"] = False
    return out


# ─── Hive helpers ─────────────────────────────────────────────────────────────


def _load_hive() -> dict:
    if HIVE_PATH.exists():
        try:
            return json.loads(HIVE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"version": 1, "last_check": None, "bees": {}}


def _save_hive(hive: dict) -> None:
    tmp = HIVE_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(hive, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(HIVE_PATH)


def _bee_summary(bee: dict) -> dict:
    """适配 v2 工蜂体系：每个浏览器账号 = 一个工蜂"""
    return {
        "bee_id": bee.get("bee_id", ""),
        "platform": bee.get("platform_name", bee.get("platform", "")),
        "account": bee.get("account_name", bee.get("account_id", "")),
        "browser_status": bee.get("browser_status", "unknown"),
        "login_status": bee.get("login_status", "unknown"),
        "current_task": bee.get("current_task"),
        "pid": bee.get("pid"),
        "vnc_port": bee.get("vnc_port"),
        "cdp_port": bee.get("cdp_port"),
        "last_url": bee.get("last_url"),
        "last_check_at": bee.get("last_check_at"),
        "created_at": bee.get("created_at"),
        # 兼容旧字段
        "status": bee.get("browser_status", "unknown"),
        "restart_count": bee.get("restart_count", 0),
        "health_issues": bee.get("health_issues", []),
        "recovery_log": bee.get("recovery_log", []),
    }


def _aggregate_status(subtasks: list) -> str:
    statuses = [s.get("status", "pending") for s in subtasks]
    if not statuses:
        return "pending"
    if all(s == "completed" for s in statuses):
        return "completed"
    if any(s == "running" for s in statuses):
        return "running"
    if any(s == "failed" for s in statuses):
        return "failed"
    return "pending"


# ─── Browser profiles helpers (hive.json is the single source of truth) ───────


def _build_profiles_from_hive(hive: dict) -> dict:
    """从 hive.json 构建 browser_profiles 兼容结构。"""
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
        ct = bee.get("current_task") or {}
        plat_map[plat_id]["accounts"].append({
            "id": bee.get("account_id", ""),
            "name": bee.get("account_name", ""),
            "status": bee.get("browser_status", "stopped"),
            "display": bee.get("display"),
            "vnc_port": bee.get("vnc_port"),
            "cdp_port": bee.get("cdp_port"),
            "pids": bee.get("pids", {}),
            "created_at": bee.get("created_at", ""),
            "current_task": ct.get("mission_id", "") if ct else None,
            "current_task_detail": ct if ct else None,
        })
    # Sync dead processes
    for plat in plat_map.values():
        for acc in plat["accounts"]:
            if acc["status"] == "running":
                pids = acc.get("pids", {})
                alive = any(_pid_alive(pid) for pid in pids.values() if pid)
                if not alive and pids:
                    acc["status"] = "stopped"
                    acc["pids"] = {}
    return {
        "platforms": list(plat_map.values()),
        "next_display": hive.get("next_display", 100),
        "next_vnc_port": hive.get("next_vnc_port", 5900),
        "next_cdp_port": hive.get("next_cdp_port", 9222),
    }


def _stop_bee_in_dashboard(bee: dict):
    """停止一个 bee 的浏览器进程（dashboard 内部用）。"""
    pids = bee.get("pids", {})
    for name in ["browser", "x11vnc", "xvfb"]:
        pid = pids.get(name)
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
    time.sleep(0.3)
    for name in ["browser", "x11vnc", "xvfb"]:
        pid = pids.get(name)
        if pid:
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
    bee["browser_status"] = "stopped"
    bee["pids"] = {}
    bee["pid"] = None
    bee["display"] = None
    bee["vnc_port"] = None
    bee["cdp_port"] = None


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError, OSError):
        return False


# ─── Scheduler helpers ────────────────────────────────────────────────────────


def _scheduler_status() -> dict:
    running = False
    pid = None
    try:
        result = subprocess.run(
            ["ps", "aux"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        for line in result.stdout.splitlines():
            if "scheduler.py" in line and "python" in line:
                parts = line.split()
                if len(parts) >= 2:
                    pid = parts[1]
                    running = True
                    break
    except Exception:
        pass

    cfg = _load_config()
    interval_min = cfg.get("inspect_interval_min", 10)
    reflect_mode = cfg.get("reflect_mode", "daily")
    reflect_interval_min = cfg.get("reflect_interval_min", 60)
    reflect_time = cfg.get("reflect_time", "00:10")

    last_inspect = ""
    last_reflect = ""
    inspect_dir = LOGS_DIR / "inspect"
    reflect_dir = LOGS_DIR / "reflect"
    if inspect_dir.exists():
        logs = sorted(inspect_dir.glob("*.log"))
        if logs:
            # Exclude cron.log
            logs = [l for l in logs if l.name != "cron.log"]
            if logs:
                last_inspect = datetime.fromtimestamp(logs[-1].stat().st_mtime).isoformat()
    if reflect_dir.exists():
        logs = sorted(reflect_dir.glob("*.log"))
        if logs:
            logs = [l for l in logs if l.name != "cron.log"]
            if logs:
                last_reflect = datetime.fromtimestamp(logs[-1].stat().st_mtime).isoformat()

    return {
        "running": running,
        "pid": pid,
        "interval_min": interval_min,
        "reflect_mode": reflect_mode,
        "reflect_interval_min": reflect_interval_min,
        "reflect_time": reflect_time,
        "last_inspect": last_inspect,
        "last_reflect": last_reflect,
    }


# ─── FastAPI app ──────────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="Arachne Dashboard", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def strip_arachne_api_prefix(request: Request, call_next):
    """前端在 /arachne/ 下运行时 getAppBase() 会返回 /arachne，
    导致 API 请求变成 /arachne/api/xxx。把这类请求映射回 /api/xxx。"""
    path = request.url.path
    if path.startswith("/arachne/api/"):
        request.scope["path"] = path[len("/arachne"):]
        request.scope["raw_path"] = request.scope["path"].encode()
    return await call_next(request)


# ─── Pydantic models ──────────────────────────────────────────────────────────


class SessionUpdate(BaseModel):
    title: Optional[str] = None
    claude_session_id: Optional[str] = None


class MessagesCreate(BaseModel):
    messages: list[dict]


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class ConfigUpdate(BaseModel):
    model_config = {"extra": "allow"}


class HoldCreate(BaseModel):
    platform: Optional[str] = None
    reason: Optional[str] = None


class HoldDelete(BaseModel):
    platform: Optional[str] = None


class BrowserPlatformCreate(BaseModel):
    name: str
    url: str


class BrowserPlatformUpdate(BaseModel):
    name: Optional[str] = None
    url: Optional[str] = None


class BrowserAccountCreate(BaseModel):
    name: str


class BrowserAccountUpdate(BaseModel):
    name: Optional[str] = None


# ─── Sessions ─────────────────────────────────────────────────────────────────


@app.get("/api/sessions")
def list_sessions():
    conn = _db()
    rows = conn.execute(
        "SELECT id, title, claude_session_id, created_at, updated_at FROM sessions ORDER BY updated_at DESC"
    ).fetchall()
    conn.close()
    return {
        "sessions": [
            {
                "id": r["id"],
                "title": r["title"],
                "claude_session_id": r["claude_session_id"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]
    }


@app.post("/api/sessions")
def create_session():
    sid = str(uuid.uuid4())
    now = int(time.time())
    conn = _db()
    conn.execute(
        "INSERT INTO sessions (id, title, claude_session_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (sid, "New conversation", None, now, now),
    )
    conn.commit()
    conn.close()
    return {"id": sid}


@app.delete("/api/sessions/{sid}")
def delete_session(sid: str):
    conn = _db()
    conn.execute("DELETE FROM sessions WHERE id = ?", (sid,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.patch("/api/sessions/{sid}")
def update_session(sid: str, data: SessionUpdate):
    conn = _db()
    row = conn.execute("SELECT id FROM sessions WHERE id = ?", (sid,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Session not found")
    updates = []
    params = []
    if data.title is not None:
        updates.append("title = ?")
        params.append(data.title)
    if data.claude_session_id is not None:
        updates.append("claude_session_id = ?")
        params.append(data.claude_session_id)
    if updates:
        updates.append("updated_at = ?")
        params.append(int(time.time()))
        params.append(sid)
        conn.execute(
            f"UPDATE sessions SET {', '.join(updates)} WHERE id = ?",
            params,
        )
        conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/sessions/{sid}/messages")
def get_messages(sid: str):
    conn = _db()
    row = conn.execute("SELECT id FROM sessions WHERE id = ?", (sid,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Session not found")
    rows = conn.execute(
        "SELECT role, content, ts FROM messages WHERE session_id = ? ORDER BY ts ASC",
        (sid,),
    ).fetchall()
    conn.close()
    return {
        "messages": [
            {"role": r["role"], "content": r["content"], "ts": r["ts"]} for r in rows
        ]
    }


@app.post("/api/sessions/{sid}/messages")
def add_messages(sid: str, data: MessagesCreate):
    conn = _db()
    row = conn.execute("SELECT id FROM sessions WHERE id = ?", (sid,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Session not found")
    for msg in data.messages:
        ts = msg.get("ts") or int(time.time())
        conn.execute(
            "INSERT INTO messages (session_id, role, content, ts) VALUES (?, ?, ?, ?)",
            (sid, msg.get("role", "user"), msg.get("content", ""), ts),
        )
    conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (int(time.time()), sid))
    conn.commit()
    conn.close()
    return {"ok": True}


# ─── Chat (SSE) ───────────────────────────────────────────────────────────────


@app.post("/api/chat")
async def chat(req: ChatRequest):
    cfg = _load_config()
    claude_bin = cfg.get("claude_bin", "claude")
    env = dict(os.environ)
    for key in ["ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL"]:
        if cfg.get(key.lower()):
            env[key] = cfg[key.lower()]
    # Also pass headless-specific keys
    if cfg.get("headless_api_key"):
        env["ANTHROPIC_API_KEY"] = cfg["headless_api_key"]
    if cfg.get("headless_base_url"):
        env["ANTHROPIC_BASE_URL"] = cfg["headless_base_url"]
    if cfg.get("headless_model"):
        env["ANTHROPIC_MODEL"] = cfg["headless_model"]
        env["ANTHROPIC_DEFAULT_SONNET_MODEL"] = cfg["headless_model"]
        env["ANTHROPIC_DEFAULT_OPUS_MODEL"] = cfg["headless_model"]
        env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] = cfg["headless_model"]

    proc = await asyncio.create_subprocess_exec(
        claude_bin,
        "-p",
        req.message,
        "--dangerously-skip-permissions",
        "--output-format=stream-json",
        "--verbose",
        "--include-partial-messages",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        env=env,
        cwd=str(PROJECT_ROOT),
    )
    # Increase stdout limit to 10MB
    if proc.stdout and hasattr(proc.stdout, "_limit"):
        proc.stdout._limit = 10 * 1024 * 1024

    async def event_stream():
        tool_input_buffer = {}  # {tool_id: partial_json}
        pending_tool = None  # {id, name, input}
        done_sent = False

        try:
            if proc.stdout:
                while True:
                    line = await proc.stdout.readline()
                    if not line:
                        break
                    text = line.decode("utf-8", errors="replace").rstrip("\n")
                    if not text:
                        continue

                    # Try to parse as stream-json
                    try:
                        event = json.loads(text)
                        event_type = event.get("type")

                        if event_type == "system" and event.get("subtype") == "init":
                            session_id = event.get("session_id")
                            if session_id:
                                payload = json.dumps({"type": "session", "session_id": session_id})
                                yield f"data: {payload}\n\n"
                            continue

                        if event_type == "stream_event":
                            ev = event.get("event", {})
                            ev_type = ev.get("type")

                            if ev_type == "content_block_start":
                                block = ev.get("content_block", {})
                                if block.get("type") == "tool_use":
                                    tool_id = block.get("id", "")
                                    tool_name = block.get("name", "unknown")
                                    pending_tool = {"id": tool_id, "name": tool_name}
                                    tool_input_buffer[tool_id] = ""
                                    payload = json.dumps({"type": "tool_start", "name": tool_name, "input": {}})
                                    yield f"data: {payload}\n\n"
                                continue

                            if ev_type == "content_block_delta":
                                delta = ev.get("delta", {})
                                delta_type = delta.get("type")
                                if delta_type == "text_delta":
                                    chunk = delta.get("text", "")
                                    if chunk:
                                        payload = json.dumps({"type": "text", "text": chunk})
                                        yield f"data: {payload}\n\n"
                                elif delta_type == "input_json_delta":
                                    partial = delta.get("partial_json", "")
                                    tool_id = pending_tool["id"] if pending_tool else ""
                                    if tool_id and partial:
                                        tool_input_buffer[tool_id] = tool_input_buffer.get(tool_id, "") + partial
                                continue

                            if ev_type == "content_block_stop":
                                if pending_tool:
                                    tool_id = pending_tool["id"]
                                    full_json = tool_input_buffer.get(tool_id, "")
                                    try:
                                        tool_input = json.loads(full_json) if full_json else {}
                                    except Exception:
                                        tool_input = {"raw": full_json}
                                    payload = json.dumps({
                                        "type": "tool_result",
                                        "name": pending_tool["name"],
                                        "result": tool_input,
                                    })
                                    yield f"data: {payload}\n\n"
                                    pending_tool = None
                                continue

                            continue

                        if event_type == "assistant":
                            message = event.get("message", {})
                            for block in message.get("content", []):
                                if block.get("type") == "text":
                                    chunk = block.get("text", "")
                                    if chunk:
                                        payload = json.dumps({"type": "text", "text": chunk})
                                        yield f"data: {payload}\n\n"
                            continue

                        if event_type == "result" and event.get("subtype") == "success":
                            session_id = event.get("session_id")
                            if session_id:
                                payload = json.dumps({"type": "done", "session_id": session_id})
                                yield f"data: {payload}\n\n"
                            else:
                                payload = json.dumps({"type": "done"})
                                yield f"data: {payload}\n\n"
                            done_sent = True
                            continue

                        # Fallback: unknown JSON line, treat as text if it has a text field
                        if "text" in event:
                            payload = json.dumps({"type": "text", "text": event["text"]})
                            yield f"data: {payload}\n\n"
                            continue

                    except json.JSONDecodeError:
                        pass

                    # Fallback to plain-text heuristic (non-JSON lines)
                    if text.startswith("▶") or text.startswith("◀") or text.startswith("⎿") or text.startswith("⎾"):
                        payload = json.dumps({"type": "tool_start", "text": text})
                    elif text.startswith("✓") or text.startswith("✗") or text.startswith("└"):
                        payload = json.dumps({"type": "tool_result", "text": text})
                    else:
                        payload = json.dumps({"type": "text", "text": text})
                    yield f"data: {payload}\n\n"

            await proc.wait()
            # If we haven't sent done yet, send it now
            if not done_sent:
                done_payload = json.dumps({"type": "done"})
                yield f"data: {done_payload}\n\n"
        except Exception as e:
            err_payload = json.dumps({"type": "error", "text": str(e)})
            yield f"data: {err_payload}\n\n"
        finally:
            try:
                proc.kill()
            except Exception:
                pass

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


# ─── Config ───────────────────────────────────────────────────────────────────


@app.get("/api/config")
def get_config():
    cfg = _load_config()
    return _mask_config(cfg)


@app.put("/api/config")
def update_config(data: dict):
    cfg = _load_config()
    old_browser_visible = cfg.get("browser_visible", True)
    cfg.update(data)
    _save_config(cfg)

    # Sync browser_visible to ~/.claude/settings.json mcpServers.playwright args
    if "browser_visible" in data and CLAUDE_SETTINGS_PATH.exists():
        try:
            settings = json.loads(CLAUDE_SETTINGS_PATH.read_text(encoding="utf-8"))
            mcp = settings.get("mcpServers", {}).get("playwright", {})
            args = mcp.get("args", [])
            new_args = []
            has_headless = False
            for arg in args:
                if arg == "--headless":
                    has_headless = True
                    if data["browser_visible"]:
                        continue  # remove --headless when visible
                new_args.append(arg)
            if not data["browser_visible"] and not has_headless:
                new_args.append("--headless")
            if "mcpServers" not in settings:
                settings["mcpServers"] = {}
            if "playwright" not in settings["mcpServers"]:
                settings["mcpServers"]["playwright"] = {}
            settings["mcpServers"]["playwright"]["args"] = new_args
            tmp = CLAUDE_SETTINGS_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(CLAUDE_SETTINGS_PATH)
        except Exception:
            pass

    return {"ok": True}


# ─── Missions & Tasks ─────────────────────────────────────────────────────────


def _read_mission_json(path: Path) -> Optional[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if "mission_id" not in data:
            return None
        # Load subtasks from sibling JSONs
        subtasks = []
        for f in path.parent.glob("*.json"):
            if f.name == "mission.json":
                continue
            try:
                st = json.loads(f.read_text(encoding="utf-8"))
                if "task_id" in st:
                    subtasks.append(st)
            except Exception:
                pass
        data["subtasks"] = subtasks
        return data
    except Exception:
        return None


@app.get("/api/missions")
def get_missions():
    missions = []
    if TASKS_DIR.exists():
        for platform_dir in TASKS_DIR.iterdir():
            if not platform_dir.is_dir():
                continue
            for mission_dir in platform_dir.iterdir():
                if not mission_dir.is_dir():
                    continue
                m_path = mission_dir / "mission.json"
                if m_path.exists():
                    m = _read_mission_json(m_path)
                    if m:
                        missions.append(m)
    return {"missions": missions}


def _attach_bees_to_mission(mission: dict, bees: dict) -> None:
    """将 hive 中的工蜂关联到 mission 的 subtasks 上。"""
    for subtask in mission.get("subtasks", []):
        task_id = subtask.get("task_id", "")
        subtask["bees"] = []
        for bee_id, bee in bees.items():
            ct = bee.get("current_task") or {}
            tj = ct.get("task_json", "")
            # 方式1: task_json 路径以 task_id.json 结尾
            if tj and tj.endswith(f"{task_id}.json"):
                subtask["bees"].append(_bee_summary(bee))
                continue
            # 方式2: bee_id == task_id
            if bee_id == task_id:
                subtask["bees"].append(_bee_summary(bee))
                continue
            # 方式3: platform + mission_id 都匹配且 bee_id 包含 task_id
            if (bee.get("platform") == mission.get("platform") and
                    ct.get("mission_id") == mission.get("mission_id") and
                    task_id in bee_id):
                subtask["bees"].append(_bee_summary(bee))


@app.get("/api/tasks")
def get_tasks():
    missions = []
    legacy_tasks = []
    hive = _load_hive()
    bees = hive.get("bees", {})

    if TASKS_DIR.exists():
        for platform_dir in TASKS_DIR.iterdir():
            if not platform_dir.is_dir():
                continue
            # Mission directories
            for mission_dir in platform_dir.iterdir():
                if not mission_dir.is_dir():
                    continue
                m_path = mission_dir / "mission.json"
                if m_path.exists():
                    m = _read_mission_json(m_path)
                    if m:
                        _attach_bees_to_mission(m, bees)
                        missions.append(m)
            # Legacy flat JSONs
            for f in platform_dir.glob("*.json"):
                try:
                    t = json.loads(f.read_text(encoding="utf-8"))
                    if "task_id" in t and "mission_id" not in t:
                        task_id = t["task_id"]
                        bee = bees.get(task_id)
                        t["bee"] = _bee_summary(bee) if bee else None
                        legacy_tasks.append(t)
                except Exception:
                    pass

    return {"missions": missions, "tasks": legacy_tasks}


# ─── Bees (v2 工蜂体系) ───────────────────────────────────────────────────────


@app.get("/api/bees")
def list_bees():
    """返回所有浏览器工蜂（v2：每个浏览器账号 = 一个工蜂）"""
    hive = _load_hive()
    bees = hive.get("bees", {})
    return {"bees": [_bee_summary(b) for b in bees.values()]}


@app.get("/api/bees/{bee_id}")
def get_bee(bee_id: str):
    hive = _load_hive()
    bee = hive.get("bees", {}).get(bee_id)
    if not bee:
        raise HTTPException(status_code=404, detail="Bee not found")
    return _bee_summary(bee)


# ─── Results ──────────────────────────────────────────────────────────────────


@app.get("/api/results")
def get_results():
    platforms: dict[str, dict] = {}
    if RESULTS_DIR.exists():
        for platform_dir in RESULTS_DIR.iterdir():
            if not platform_dir.is_dir():
                continue
            files = []
            for f in platform_dir.iterdir():
                if not f.is_file():
                    continue
                if f.name.startswith("."):
                    continue
                stat = f.stat()
                row_count = 0
                if f.suffix.lower() == ".csv":
                    try:
                        with open(f, "r", encoding="utf-8", errors="replace") as fp:
                            row_count = sum(1 for _ in fp) - 1  # minus header
                            if row_count < 0:
                                row_count = 0
                    except Exception:
                        pass
                files.append(
                    {
                        "name": f.name,
                        "path": str(f.relative_to(PROJECT_ROOT)),
                        "size_bytes": stat.st_size,
                        "rows": row_count,
                        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                        "type": f.suffix.lower().lstrip(".") or "unknown",
                    }
                )
            files.sort(key=lambda x: x["modified"], reverse=True)
            platforms[platform_dir.name] = {"files": files}
    return {"platforms": platforms}


@app.get("/api/results/preview")
def preview_csv(path: str, rows: int = Query(default=20, ge=1, le=1000)):
    file_path = PROJECT_ROOT / path
    if not file_path.exists() or not str(file_path).endswith(".csv"):
        raise HTTPException(status_code=404, detail="CSV file not found")
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f)
            columns = reader.fieldnames or []
            data_rows = []
            for i, row in enumerate(reader):
                if i >= rows:
                    break
                data_rows.append(dict(row))
            # Total rows
            total = len(data_rows)
            # Re-read for total count if needed
            with open(file_path, "r", encoding="utf-8", errors="replace") as f2:
                total = sum(1 for _ in f2) - 1
                if total < 0:
                    total = 0
        return {"columns": columns, "rows": data_rows, "total_rows": total}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/results/download")
def download_csv(path: str):
    file_path = PROJECT_ROOT / path
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        file_path,
        media_type="text/csv",
        filename=file_path.name,
    )


# ─── Accounts ─────────────────────────────────────────────────────────────────


@app.get("/api/accounts")
def get_accounts():
    platforms: dict[str, dict] = {}
    hive = _load_hive()
    # Build from hive.json
    for bee in hive.get("bees", {}).values():
        plat_id = bee.get("platform", "")
        if plat_id not in platforms:
            platforms[plat_id] = {"accounts": []}
        platforms[plat_id]["accounts"].append(
            {
                "account": bee.get("account_name", ""),
                "login_type": "browser",
                "cookie_path": f"cookies/{plat_id}/{bee.get('account_id', '')}.json",
                "cookie_exists": False,
                "status": bee.get("browser_status", "stopped"),
                "last_used": "",
                "remark": "",
            }
        )

    # Also read CSV files from accounts/ if they exist
    if ACCOUNTS_DIR.exists():
        for csv_file in ACCOUNTS_DIR.glob("*.csv"):
            plat_name = csv_file.stem
            try:
                with open(csv_file, "r", encoding="utf-8-sig") as f:
                    reader = csv.DictReader(f)
                    rows = list(reader)
                if plat_name not in platforms:
                    platforms[plat_name] = {"accounts": []}
                existing_names = {a["account"] for a in platforms[plat_name]["accounts"]}
                for row in rows:
                    name = row.get("account", row.get("name", ""))
                    if name and name not in existing_names:
                        platforms[plat_name]["accounts"].append(
                            {
                                "account": name,
                                "login_type": row.get("login_type", "unknown"),
                                "cookie_path": row.get("cookie_path", ""),
                                "cookie_exists": bool(row.get("cookie_path", "") and (PROJECT_ROOT / row.get("cookie_path", "")).exists()),
                                "status": row.get("status", "active"),
                                "last_used": row.get("last_used", ""),
                                "remark": row.get("remark", ""),
                            }
                        )
            except Exception:
                pass

    return {"platforms": platforms}


# ─── Inspection Logs ──────────────────────────────────────────────────────────


def _parse_log_filename(name: str) -> dict:
    """Parse inspect log filename to extract type and timestamps."""
    # Format: YYYYMMDD_HHMMSS.log (inspect) or YYYYMMDD.log (reflect)
    if re.match(r"^\d{8}_\d{6}\.log$", name):
        return {"type": "inspect", "started_at": name[:15], "finished_at": ""}
    elif re.match(r"^\d{8}\.log$", name):
        return {"type": "reflect", "started_at": name[:8], "finished_at": ""}
    return {"type": "inspect", "started_at": "", "finished_at": ""}


@app.get("/api/inspect-logs")
def get_inspect_logs():
    entries = []
    for subdir in ["inspect", "reflect"]:
        d = LOGS_DIR / subdir
        if not d.exists():
            continue
        for f in d.glob("*.log"):
            if f.name == "cron.log":
                continue
            stat = f.stat()
            parsed = _parse_log_filename(f.name)
            # Try to read exit code from last line
            exit_code = None
            try:
                with open(f, "r", encoding="utf-8", errors="replace") as fp:
                    lines = fp.readlines()
                    for line in reversed(lines):
                        m = re.search(r"exit=(\d+)", line)
                        if m:
                            exit_code = int(m.group(1))
                            break
            except Exception:
                pass
            entries.append(
                {
                    "file": str(f.relative_to(PROJECT_ROOT)),
                    "name": f.name,
                    "type": parsed["type"],
                    "started_at": parsed["started_at"],
                    "finished_at": parsed["finished_at"],
                    "exit_code": exit_code,
                    "size_bytes": stat.st_size,
                }
            )
    entries.sort(key=lambda x: x["name"], reverse=True)
    return {"entries": entries}


@app.get("/api/inspect-logs/content")
def get_inspect_log_content(path: str):
    file_path = PROJECT_ROOT / path
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Log file not found")
    try:
        stat = file_path.stat()
        content = file_path.read_text(encoding="utf-8", errors="replace")
        return {"content": content, "size": stat.st_size}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── Scheduler ────────────────────────────────────────────────────────────────


@app.get("/api/scheduler-status")
def scheduler_status():
    return _scheduler_status()


@app.post("/api/scheduler/start")
def start_scheduler():
    status = _scheduler_status()
    if status["running"]:
        return {"ok": True}
    try:
        subprocess.Popen(
            ["python3", str(SCHEDULER_PATH)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            cwd=str(PROJECT_ROOT),
        )
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/scheduler/stop")
def stop_scheduler():
    status = _scheduler_status()
    if not status["running"] or not status["pid"]:
        return {"ok": True}
    try:
        os.kill(int(status["pid"]), signal.SIGTERM)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── Hold ─────────────────────────────────────────────────────────────────────


@app.get("/api/hold")
def get_hold(platform: Optional[str] = None):
    holds: dict[str, str] = {}
    if TASKS_DIR.exists():
        for plat_dir in TASKS_DIR.iterdir():
            if not plat_dir.is_dir():
                continue
            hold_file = plat_dir / "HOLD"
            if hold_file.exists():
                reason = hold_file.read_text(encoding="utf-8").strip()
                holds[plat_dir.name] = reason or "paused"
    if platform:
        return {"holds": {platform: holds.get(platform, "")} if platform in holds else {}}
    return {"holds": holds}


@app.post("/api/hold")
def create_hold(data: HoldCreate):
    plat = data.platform or "global"
    target_dir = TASKS_DIR / plat
    if plat != "global":
        target_dir.mkdir(parents=True, exist_ok=True)
    else:
        target_dir = TASKS_DIR
    if target_dir.exists():
        hold_file = target_dir / "HOLD"
        hold_file.write_text(data.reason or "paused", encoding="utf-8")
    return {"ok": True}


@app.delete("/api/hold")
def delete_hold(data: HoldDelete):
    plat = data.platform or "global"
    target_dir = TASKS_DIR / plat
    if plat == "global":
        target_dir = TASKS_DIR
    if target_dir.exists():
        hold_file = target_dir / "HOLD"
        if hold_file.exists():
            hold_file.unlink()
    return {"ok": True}


# ─── Browser Profiles (single source of truth: hive.json) ─────────────────────


@app.get("/api/browser-profiles")
def get_browser_profiles():
    hive = _load_hive()
    return _build_profiles_from_hive(hive)


@app.post("/api/browser-profiles/platforms")
def create_browser_platform(data: BrowserPlatformCreate):
    hive = _load_hive()
    plat_id = re.sub(r"[^a-zA-Z0-9_]", "_", data.name).lower()
    existing_ids = {p["id"] for p in hive.get("platforms", [])}
    base_id = plat_id
    counter = 1
    while plat_id in existing_ids:
        plat_id = f"{base_id}_{counter}"
        counter += 1
    platform = {"id": plat_id, "name": data.name, "url": data.url}
    hive.setdefault("platforms", []).append(platform)
    _save_hive(hive)
    return {"ok": True, "platform": platform}


@app.put("/api/browser-profiles/platforms/{pid}")
def update_browser_platform(pid: str, data: BrowserPlatformUpdate):
    hive = _load_hive()
    for p in hive.get("platforms", []):
        if p["id"] == pid:
            if data.name is not None:
                p["name"] = data.name
            if data.url is not None:
                p["url"] = data.url
                for bee in hive.get("bees", {}).values():
                    if bee.get("platform") == pid:
                        bee["platform_url"] = data.url
            _save_hive(hive)
            return {"ok": True, "platform": p}
    raise HTTPException(status_code=404, detail="Platform not found")


@app.delete("/api/browser-profiles/platforms/{pid}")
def delete_browser_platform(pid: str):
    hive = _load_hive()
    platforms = hive.get("platforms", [])
    for i, p in enumerate(platforms):
        if p["id"] == pid:
            for bee_id in list(hive.get("bees", {}).keys()):
                bee = hive["bees"][bee_id]
                if bee.get("platform") == pid:
                    if bee.get("browser_status") == "running":
                        _stop_bee_in_dashboard(bee)
                    del hive["bees"][bee_id]
            platforms.pop(i)
            _save_hive(hive)
            return {"ok": True}
    raise HTTPException(status_code=404, detail="Platform not found")


@app.post("/api/browser-profiles/platforms/{pid}/accounts")
def create_browser_account(pid: str, data: BrowserAccountCreate):
    hive = _load_hive()
    platform = next((p for p in hive.get("platforms", []) if p["id"] == pid), None)
    if not platform:
        raise HTTPException(status_code=404, detail="Platform not found")
    acc_id = re.sub(r"[^a-zA-Z0-9_]", "_", data.name).lower()
    existing_ids = {b.get("account_id") for b in hive.get("bees", {}).values() if b.get("platform") == pid}
    base_id = f"{pid}_{acc_id}"
    counter = 1
    while acc_id in existing_ids:
        acc_id = f"{base_id}_{counter}"
        counter += 1
    bee_id = acc_id
    bee = {
        "bee_id": bee_id,
        "platform": pid,
        "platform_name": platform.get("name", pid),
        "account_id": acc_id,
        "account_name": data.name,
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
    return {"ok": True, "account": {
        "id": acc_id, "name": data.name, "status": "stopped",
        "display": None, "vnc_port": None, "cdp_port": None,
        "pids": {}, "created_at": bee["created_at"],
    }}


@app.put("/api/browser-profiles/platforms/{pid}/accounts/{aid}")
def update_browser_account(pid: str, aid: str, data: BrowserAccountUpdate):
    hive = _load_hive()
    for bee in hive.get("bees", {}).values():
        if bee.get("platform") == pid and bee.get("account_id") == aid:
            if data.name is not None:
                bee["account_name"] = data.name
            _save_hive(hive)
            return {"ok": True, "account": {
                "id": aid, "name": bee["account_name"],
                "status": bee.get("browser_status", "stopped"),
                "display": bee.get("display"), "vnc_port": bee.get("vnc_port"),
                "cdp_port": bee.get("cdp_port"), "pids": bee.get("pids", {}),
                "created_at": bee.get("created_at", ""),
            }}
    raise HTTPException(status_code=404, detail="Account not found")


@app.delete("/api/browser-profiles/platforms/{pid}/accounts/{aid}")
def delete_browser_account(pid: str, aid: str):
    hive = _load_hive()
    for bee_id, bee in list(hive.get("bees", {}).items()):
        if bee.get("platform") == pid and bee.get("account_id") == aid:
            if bee.get("browser_status") == "running":
                _stop_bee_in_dashboard(bee)
            del hive["bees"][bee_id]
            _save_hive(hive)
            return {"ok": True}
    raise HTTPException(status_code=404, detail="Account not found")


def _find_chrome_window(display_num: int) -> Optional[int]:
    """Find the top-level Chromium browser window on a given X display."""
    try:
        from Xlib import display as xdisplay
        d = xdisplay.Display(f":{display_num}")
        root = d.screen().root

        def search(win):
            try:
                cls = win.get_wm_class()
                if cls and "chromium" in str(cls).lower():
                    return win.id
            except Exception:
                pass
            try:
                for child in win.query_tree().children:
                    result = search(child)
                    if result:
                        return result
            except Exception:
                pass
            return None

        wid = search(root)
        d.close()
        return wid
    except Exception:
        return None


def _update_vnc_token(account_id: str, host_port: Optional[str]):
    """Add or remove a token from vnc_tokens.json."""
    tokens = {}
    if VNC_TOKENS_PATH.exists():
        try:
            for line in VNC_TOKENS_PATH.read_text().splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    tokens[k.strip()] = v.strip()
        except Exception:
            pass

    if host_port:
        tokens[account_id] = host_port
    else:
        tokens.pop(account_id, None)

    lines = [f"{k}: {v}\n" for k, v in sorted(tokens.items())]
    VNC_TOKENS_PATH.write_text("".join(lines), encoding="utf-8")


@app.post("/api/browser-profiles/platforms/{pid}/accounts/{aid}/start")
def start_browser_account(pid: str, aid: str):
    hive = _load_hive()
    bee = next((b for b in hive.get("bees", {}).values() if b.get("platform") == pid and b.get("account_id") == aid), None)
    if not bee:
        raise HTTPException(status_code=404, detail="Account not found")
    if bee.get("browser_status") == "running":
        return {"ok": True, "account": {
            "id": aid, "name": bee.get("account_name", ""), "status": "running",
            "display": bee.get("display"), "vnc_port": bee.get("vnc_port"),
            "cdp_port": bee.get("cdp_port"), "pids": bee.get("pids", {}),
            "created_at": bee.get("created_at", ""),
        }}

    next_display = hive.get("next_display", 100)
    next_vnc = hive.get("next_vnc_port", 5900)
    next_cdp = hive.get("next_cdp_port", 9222)
    bee["display"] = next_display
    bee["vnc_port"] = next_vnc
    bee["cdp_port"] = next_cdp
    hive["next_display"] = next_display + 1
    hive["next_vnc_port"] = next_vnc + 1
    hive["next_cdp_port"] = next_cdp + 1

    platform = next((p for p in hive.get("platforms", []) if p["id"] == pid), None)
    platform_url = platform.get("url", "") if platform else bee.get("platform_url", "")

    user_data_dir = PROJECT_ROOT / "cookies" / pid / aid / "browser_profile"
    user_data_dir.mkdir(parents=True, exist_ok=True)

    is_mac = _platform.system() == "Darwin"

    if is_mac:
        # macOS: 不需要 Xvfb/x11vnc，直接启动浏览器窗口
        browser_proc = subprocess.Popen(
            ["python3", str(LAUNCH_BROWSER_PATH), aid, platform_url, str(user_data_dir), str(next_cdp)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, cwd=str(PROJECT_ROOT),
        )
        time.sleep(2)
        # 验证 CDP 端口可用
        cdp_ok = False
        for _ in range(10):
            try:
                urllib.request.urlopen(f"http://localhost:{next_cdp}/json/version", timeout=1)
                cdp_ok = True
                break
            except Exception:
                time.sleep(1)
        if not cdp_ok:
            try:
                os.kill(browser_proc.pid, signal.SIGKILL)
            except Exception:
                pass
            raise HTTPException(status_code=500, detail="Browser CDP port did not open")
        bee["vnc_port"] = None
        bee["pids"] = {"browser": browser_proc.pid}
        bee["pid"] = browser_proc.pid
    else:
        # Linux: Xvfb + x11vnc
        # 1) Start Xvfb
        xvfb_proc = subprocess.Popen(
            ["Xvfb", f":{next_display}", "-screen", "0", "1366x768x24", "-ac"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        )
        time.sleep(2)

        # 2) Start browser with DISPLAY set
        env = os.environ.copy()
        env["DISPLAY"] = f":{next_display}"
        browser_proc = subprocess.Popen(
            ["python3", str(LAUNCH_BROWSER_PATH), aid, platform_url, str(user_data_dir), str(next_cdp)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, cwd=str(PROJECT_ROOT), env=env,
        )

        # 3) Wait for Chrome window
        chrome_wid = None
        for _ in range(30):
            chrome_wid = _find_chrome_window(next_display)
            if chrome_wid:
                break
            time.sleep(1)

        if not chrome_wid:
            try:
                os.kill(xvfb_proc.pid, signal.SIGKILL)
            except Exception:
                pass
            try:
                os.kill(browser_proc.pid, signal.SIGKILL)
            except Exception:
                pass
            raise HTTPException(status_code=500, detail="Chrome window did not appear")

        # 4) Start x11vnc
        x11vnc_proc = subprocess.Popen(
            ["x11vnc", f"-display=:{next_display}", f"-id", f"0x{chrome_wid:X}",
             "-forever", "-nopw", "-listen", "127.0.0.1", "-rfbport", str(next_vnc),
             "-shared", "-noxdamage"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        )
        time.sleep(1)

        # 5) Update token
        _update_vnc_token(aid, f"127.0.0.1:{next_vnc}")

        bee["pids"] = {"xvfb": xvfb_proc.pid, "browser": browser_proc.pid, "x11vnc": x11vnc_proc.pid}
        bee["pid"] = browser_proc.pid

    bee["browser_status"] = "running"
    _save_hive(hive)
    return {"ok": True, "account": {
        "id": aid, "name": bee.get("account_name", ""), "status": "running",
        "display": next_display, "vnc_port": next_vnc, "cdp_port": next_cdp,
        "pids": bee["pids"], "created_at": bee.get("created_at", ""),
    }}


@app.post("/api/browser-profiles/platforms/{pid}/accounts/{aid}/stop")
def stop_browser_account(pid: str, aid: str):
    hive = _load_hive()
    bee = next((b for b in hive.get("bees", {}).values() if b.get("platform") == pid and b.get("account_id") == aid), None)
    if not bee:
        raise HTTPException(status_code=404, detail="Account not found")
    pids = bee.get("pids", {})
    # 1) SIGTERM
    for key, pid_val in list(pids.items()):
        if pid_val:
            try:
                os.kill(pid_val, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
    time.sleep(0.5)
    # 2) SIGKILL 兜底（高负载时 SIGTERM 可能无响应）
    for key, pid_val in list(pids.items()):
        if pid_val:
            try:
                os.kill(pid_val, 0)  # 检查是否仍存活
                os.kill(pid_val, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
    # 3) 清理 Chrome 子进程残留（renderer/gpu-process 等）
    # Chrome 命令行包含 user_data_dir 路径，其中有 account_id
    try:
        subprocess.run(
            ["pkill", "-9", "-f", f"chrome.*{aid}"],
            capture_output=True, timeout=5,
        )
    except Exception:
        pass
    vnc_port = bee.get("vnc_port")
    if vnc_port:
        try:
            subprocess.run(
                ["pkill", "-f", f"x11vnc.*:{bee.get('display', '')}"],
                capture_output=True, timeout=5,
            )
        except Exception:
            pass
    _update_vnc_token(aid, None)
    bee["browser_status"] = "stopped"
    bee["pids"] = {}
    bee["pid"] = None
    bee["display"] = None
    bee["vnc_port"] = None
    bee["cdp_port"] = None
    _save_hive(hive)
    return {"ok": True, "account": {
        "id": aid, "name": bee.get("account_name", ""), "status": "stopped",
        "display": None, "vnc_port": None, "cdp_port": None,
        "pids": {}, "created_at": bee.get("created_at", ""),
    }}


# ─── Static files & SPA fallback ──────────────────────────────────────────────


@app.get("/assets/{filepath:path}")
def serve_assets(filepath: str):
    asset_path = FRONTEND_DIST / "assets" / filepath
    if asset_path.exists() and asset_path.is_file():
        return FileResponse(asset_path)
    raise HTTPException(status_code=404, detail="Asset not found")


@app.get("/{filepath:path}")
def serve_root(filepath: str):
    # API routes are handled by other handlers
    if filepath.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found")
    # Handle /arachne/assets/ prefix (Vite base: /arachne/)
    if filepath.startswith("arachne/assets/"):
        asset_path = FRONTEND_DIST / "assets" / filepath[15:]
        if asset_path.exists() and asset_path.is_file():
            return FileResponse(asset_path)
        raise HTTPException(status_code=404, detail="Asset not found")
    # Serve static files if they exist
    static_path = FRONTEND_DIST / filepath
    if static_path.exists() and static_path.is_file():
        return FileResponse(static_path)
    # SPA fallback
    index_path = FRONTEND_DIST / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    raise HTTPException(status_code=404, detail="Not found")


# ─── Main ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=PORT)
