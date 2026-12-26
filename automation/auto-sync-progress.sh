#!/usr/bin/env bash
# Kept for older setups. sync-state.sh is the only place chapter status is decided.
set -euo pipefail
exec "$(dirname "$0")/../sync-state.sh" --quiet
