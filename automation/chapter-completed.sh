#!/usr/bin/env bash
set -euo pipefail

# Claude Code and Codex send SubagentStop JSON on stdin. Consume the payload so
# the script keeps the lifecycle contract even though current maintenance only
# needs the completed chapter on disk.
hook_input="$(cat || true)"

latest_chapter="$(ls -t manuscript/chapters/chapter-*.md 2>/dev/null | head -n 1 || true)"
if [[ -z "$latest_chapter" ]]; then
  exit 0
fi

./sync-state.sh --quiet
automation/quality-check.sh "$latest_chapter" >/dev/null 2>&1 || true

chapter_num="$(basename "$latest_chapter" | grep -oE '[0-9]+' | head -n 1)"
chapter_num=$((10#$chapter_num))
word_count="$(wc -w < "$latest_chapter" | tr -d ' ')"

# Review reminders are set and cleared by sync-state.sh, so they also work when
# a chapter was written without a subagent.
printf '%s chapter=%s words=%s file=%s\n' \
  "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  "$chapter_num" \
  "$word_count" \
  "$latest_chapter" >> automation/completions.log
