#!/usr/bin/env bash
# session_capture_stop.sh — Stop hook
# Captures session end with git state and last assistant message head.
set -euo pipefail

PAYLOAD=$(cat)
SID=$(echo "$PAYLOAD" | jq -r '.session_id // ""')
CWD=$(echo "$PAYLOAD" | jq -r '.cwd // ""')
[ -z "$SID" ] && exit 0
DIR="$CWD/.ii/sessions"
mkdir -p "$DIR" 2>/dev/null || exit 0
F="$DIR/$SID.jsonl"
TS=$(date -u +%FT%TZ)

GH=$(git -C "$CWD" rev-parse --short HEAD 2>/dev/null || echo "")
DIRTY=$(git -C "$CWD" status --porcelain 2>/dev/null | wc -l | tr -d ' ' || true)
[ -z "$DIRTY" ] && DIRTY=0
LM=$(echo "$PAYLOAD" | jq -r '.last_assistant_message // ""' | head -c 200)

jq -nc \
  --arg sid "$SID" \
  --arg ts "$TS" \
  --arg gh "$GH" \
  --argjson dirty "${DIRTY:-0}" \
  --arg lm "$LM" \
  '{kind:"stop",session_id:$sid,ts:$ts,git_head:$gh,git_dirty:$dirty,last_message_head:$lm}' \
  >> "$F" || true

CFG="$CWD/.ii/automation/config.yaml"
if [ -f "$CFG" ] && grep -qiE '^\s*tagging_enabled:\s*true' "$CFG"; then
  (ii sessions tag --session "$SID" >/dev/null 2>&1 &) || true
fi

exit 0
