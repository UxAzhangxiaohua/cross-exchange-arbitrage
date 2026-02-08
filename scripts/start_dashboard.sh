#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="${ROOT_DIR}/.run/dashboard.pid"
LOG_FILE="${ROOT_DIR}/.logs/dashboard.log"
CONFIG_FILE="${ROOT_DIR}/config/monitor_dashboard.yaml"

mkdir -p "${ROOT_DIR}/.run" "${ROOT_DIR}/.logs"

if [[ -f "${PID_FILE}" ]]; then
  PID="$(cat "${PID_FILE}")"
  if kill -0 "${PID}" 2>/dev/null; then
    echo "dashboard already running (pid ${PID})"
    exit 0
  fi
fi

PYTHONPATH="${ROOT_DIR}/src" nohup python -m runtime.monitor_dashboard_cli -c "${CONFIG_FILE}" >"${LOG_FILE}" 2>&1 &
PID=$!
echo "${PID}" > "${PID_FILE}"

echo "dashboard started (pid ${PID})"
echo "http://127.0.0.1:8088  ws://127.0.0.1:9988"
