#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="${ROOT_DIR}/.run/dashboard.pid"

if [[ ! -f "${PID_FILE}" ]]; then
  echo "dashboard not running"
  exit 0
fi

PID="$(cat "${PID_FILE}")"
if kill -0 "${PID}" 2>/dev/null; then
  kill "${PID}"
  echo "dashboard stopped (pid ${PID})"
else
  echo "dashboard pid file exists but process not running"
fi

rm -f "${PID_FILE}"
