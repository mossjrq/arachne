#!/bin/bash
# Arachne 自省系统 — 每天 00:10 由 crontab 调起
# 无头运行 Claude Code，回顾运行数据，优化流程和脚本
set -euo pipefail

PROJECT_ROOT="/Users/moss/code/arachne"
LOCK_FILE="/tmp/arachne_reflect.lock"
LOG_DIR="${PROJECT_ROOT}/logs/reflect"
TIMESTAMP=$(date +%Y%m%d)
LOG_FILE="${LOG_DIR}/${TIMESTAMP}.log"

# 并发保护
exec 200>"${LOCK_FILE}"
if ! flock -n 200; then
    echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] 上一次自省仍在运行，跳过" >> "${LOG_DIR}/cron.log"
    exit 0
fi

mkdir -p "${LOG_DIR}"

# 如果今天已有自省日志（手动触发或重复执行），追加而非覆盖
exec >> "${LOG_FILE}" 2>&1

echo "=== 自省开始 $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="

cd "${PROJECT_ROOT}"
/opt/homebrew/bin/claude -p "$(cat prompts/reflect.md)" \
    --dangerously-skip-permissions \
    --output-format text \
    --max-budget-usd 5.0

EXIT_CODE=$?

echo "=== 自省结束 $(date -u +%Y-%m-%dT%H:%M:%SZ) exit=${EXIT_CODE} ==="

# 清理30天前的自省日志
find "${LOG_DIR}" -name "*.log" -not -name "cron.log" -mtime +30 -delete

exit ${EXIT_CODE}
