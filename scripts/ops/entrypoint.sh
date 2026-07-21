#!/bin/bash
# Arachne 容器启动脚本
# X/VNC 服务以 root 启动；Claude Code 进程以 arachne 用户运行
set -e

# ─── 虚拟显示器 ──────────────────────────────────────────────────
echo "[entrypoint] Starting virtual display..."
Xvfb :99 -screen 0 1366x768x24 -ac &
export DISPLAY=:99
sleep 1

# 极简窗口管理器
fluxbox -display :99 &>/dev/null &
sleep 0.5

# ─── VNC 服务 ──────────────────────────────────────────────────
echo "[entrypoint] Starting VNC server..."
x11vnc -display :99 \
    -forever -nopw \
    -listen 127.0.0.1 -rfbport 5900 \
    -shared -quiet -noncache \
    &>/tmp/x11vnc.log &
sleep 0.5

# ─── noVNC ──────────────────────────────────────────────────────
echo "[entrypoint] Starting noVNC on port 6080..."
websockify \
    --web /usr/share/novnc \
    --log-file /tmp/novnc.log \
    0.0.0.0:6080 \
    127.0.0.1:5900 \
    &

# named volume 首次挂载时确保 arachne 用户有写权限
chown -R arachne:arachne /app/data /app/tasks /app/results /app/cookies \
    /app/accounts /app/platforms /app/prompts /app/logs \
    /home/arachne 2>/dev/null || true

# ─── Arachne 服务（以 arachne 非 root 用户运行）─────────────────
echo "[entrypoint] Starting scheduler..."
gosu arachne bash -c "cd /app && DISPLAY=:99 python scripts/ops/scheduler.py" &

echo "[entrypoint] Starting dashboard..."
exec gosu arachne bash -c "cd /app && DISPLAY=:99 exec python dashboard.py"
