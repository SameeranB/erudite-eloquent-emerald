#!/usr/bin/env bash
# session_capture_tool.sh — PostToolUse hook
# Captures each tool call with target, success, and duration.
set -euo pipefail

PAYLOAD=$(cat)
SID=$(echo "$PAYLOAD" | jq -r '.session_id // ""')
CWD=$(echo "$PAYLOAD" | jq -r '.cwd // ""')
[ -z "$SID" ] && exit 0
DIR="$CWD/.ii/sessions"
mkdir -p "$DIR" 2>/dev/null || exit 0
F="$DIR/$SID.jsonl"
TS=$(date -u +%FT%TZ)

TN=$(echo "$PAYLOAD" | jq -r '.tool_name // ""')
TGT=$(echo "$PAYLOAD" | jq -r '.tool_input.file_path // .tool_input.path // .tool_input.pattern // .tool_input.command // ""' | head -c 200)
OK=$(echo "$PAYLOAD" | jq -r '.tool_response.success // true')
DUR=$(echo "$PAYLOAD" | jq -r '.duration_ms // 0')

jq -nc \
  --arg sid "$SID" \
  --arg ts "$TS" \
  --arg tn "$TN" \
  --arg tgt "$TGT" \
  --argjson ok "$OK" \
  --argjson dur "$DUR" \
  '{kind:"tool",session_id:$sid,ts:$ts,tool:$tn,target:$tgt,success:$ok,duration_ms:$dur}' \
  >> "$F" || true
