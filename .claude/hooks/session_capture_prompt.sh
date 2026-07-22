#!/usr/bin/env bash
# session_capture_prompt.sh — UserPromptSubmit hook
# Captures each user prompt with correction-detection and git context.
set -euo pipefail

PAYLOAD=$(cat)
SID=$(echo "$PAYLOAD" | jq -r '.session_id // ""')
CWD=$(echo "$PAYLOAD" | jq -r '.cwd // ""')
[ -z "$SID" ] && exit 0
DIR="$CWD/.ii/sessions"
mkdir -p "$DIR" 2>/dev/null || exit 0
F="$DIR/$SID.jsonl"
TS=$(date -u +%FT%TZ)

PROMPT=$(echo "$PAYLOAD" | jq -r '.prompt // ""')
HEAD=$(echo "$PROMPT" | head -c 200)
CORR=$(echo "$HEAD" | grep -qiE "\b(no |don'?t|stop|actually|instead|wrong|revert|undo|not what|should have)\b" && echo true || echo false)
GH=$(git -C "$CWD" rev-parse --short HEAD 2>/dev/null || echo "")

jq -nc \
  --arg sid "$SID" \
  --arg ts "$TS" \
  --argjson corr "$CORR" \
  --arg ph "$HEAD" \
  --arg gh "$GH" \
  '{kind:"prompt",session_id:$sid,ts:$ts,is_correction:$corr,prompt_head:$ph,git_head:$gh}' \
  >> "$F" || true
