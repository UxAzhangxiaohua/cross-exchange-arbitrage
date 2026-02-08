#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="${ROOT_DIR}/.run/arb.pid"
LOG_FILE="${ROOT_DIR}/.logs/arb.log"
CONFIG_FILE="${ROOT_DIR}/config/edgex_lighter.yaml"

mkdir -p "${ROOT_DIR}/.run" "${ROOT_DIR}/.logs"

if [[ -f "${PID_FILE}" ]]; then
  PID="$(cat "${PID_FILE}")"
  if kill -0 "${PID}" 2>/dev/null; then
    echo "arb already running (pid ${PID})"
    exit 0
  fi
fi

PYTHONPATH="${ROOT_DIR}/src" nohup python -m runtime.edgex_lighter_cli -c "${CONFIG_FILE}" >"${LOG_FILE}" 2>&1 &
PID=$!
echo "${PID}" > "${PID_FILE}"

echo "arb started (pid ${PID})"
