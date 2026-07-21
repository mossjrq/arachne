#!/bin/bash
# Arachne 巡检系统 — 每10分钟由 crontab 调起
# 无头运行 Claude Code，执行蜂群健康检查和自动恢复
set -euo pipefail

PROJECT_ROOT="/Users/moss/code/arachne"
LOCK_FILE="/tmp/arachne_inspect.lock"
LOG_DIR="${PROJECT_ROOT}/logs/inspect"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_FILE="${LOG_DIR}/${TIMESTAMP}.log"

# 并发保护：如果上一次巡检还在运行，直接退出
exec 200>"${LOCK_FILE}"
if ! flock -n 200; then
    echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] 上一次巡检仍在运行，跳过" >> "${LOG_DIR}/cron.log"
    exit 0
fi

mkdir -p "${LOG_DIR}"
exec >> "${LOG_FILE}" 2>&1

echo "=== 巡检开始 $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="

cd "${PROJECT_ROOT}"
/opt/homebrew/bin/claude -p "$(cat prompts/inspect.md)" \
    --dangerously-skip-permissions \
    --output-format text \


EXIT_CODE=$?

echo "=== 巡检结束 $(date -u +%Y-%m-%dT%H:%M:%SZ) exit=${EXIT_CODE} ==="

# 清理7天前的巡检日志
find "${LOG_DIR}" -name "*.log" -not -name "cron.log" -mtime +7 -delete

exit ${EXIT_CODE}
