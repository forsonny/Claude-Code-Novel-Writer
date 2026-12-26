#!/usr/bin/env bash
set -euo pipefail

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 is required for state synchronization." >&2
  exit 1
fi

exec python3 "$(dirname "$0")/automation/chapter_state.py" sync "$@"
