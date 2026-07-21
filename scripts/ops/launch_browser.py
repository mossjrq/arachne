"""
Launch a Playwright persistent browser context for a given profile.

Usage: python launch_browser.py <profile_id> <url> <user_data_dir> [cdp_port]

Runs until killed. Browser state is persisted to user_data_dir.
Exposes CDP endpoint on cdp_port for external automation.
"""

import os
import sys
import signal
from pathlib import Path
from playwright.sync_api import sync_playwright


def main():
    if len(sys.argv) < 4:
        print("Usage: launch_browser.py <profile_id> <url> <user_data_dir> [cdp_port]", file=sys.stderr)
        sys.exit(1)

    profile_id = sys.argv[1]
    url = sys.argv[2]
    user_data_dir = Path(sys.argv[3])
    cdp_port = int(sys.argv[4]) if len(sys.argv) > 4 else None
    user_data_dir.mkdir(parents=True, exist_ok=True)

    pw = sync_playwright().start()

    args = ["--no-sandbox", "--disable-dev-shm-usage"]
    if cdp_port:
        args.append(f"--remote-debugging-port={cdp_port}")

    context = pw.chromium.launch_persistent_context(
        user_data_dir=str(user_data_dir),
        headless=False,
        args=args,
        viewport={"width": 1366, "height": 768},
        locale="zh-CN",
        env={"DISPLAY": os.environ.get("DISPLAY", ":0")},
    )

    if context.pages:
        page = context.pages[0]
    else:
        page = context.new_page()

    page.goto(url, wait_until="domcontentloaded", timeout=30000)

    if cdp_port:
        print(f"CDP listening on http://localhost:{cdp_port}", flush=True)

    def handle_signal(signum, frame):
        try:
            context.close()
        except Exception:
            pass
        pw.stop()
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    # Keep alive — block until context is closed externally
    try:
        context.pages[0].wait_for_event("close", timeout=0)
    except Exception:
        pass
    finally:
        try:
            context.close()
        except Exception:
            pass
        pw.stop()


if __name__ == "__main__":
    main()
