#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${ROOT_DIR}/.logs"
PROCESS="${1:-dashboard}"
LINES="${2:-200}"

LOG_FILE="${LOG_DIR}/${PROCESS}.log"

if [[ ! -f "${LOG_FILE}" ]]; then
  echo "log not found: ${LOG_FILE}"
  echo "usage: $0 [dashboard|arb] [lines]"
  exit 1
fi

echo "==> ${LOG_FILE} (last ${LINES} lines)"
tail -n "${LINES}" "${LOG_FILE}"
