#!/usr/bin/env bash
# agents_md_injector.sh — PostToolUse hook
# When any tool accesses a directory, walk up from that dir to the nearest .git
# and inject any AGENTS.md files not yet seen this session as additionalContext.
set -euo pipefail

PAYLOAD=$(cat)
TOOL_NAME=$(echo "$PAYLOAD" | jq -r '.tool_name // ""')

# --- Determine which directory to check ---
TARGET_DIR=""

if [[ "$TOOL_NAME" == "Bash" ]]; then
  WORKING_DIR=$(echo "$PAYLOAD" | jq -r '.tool_input.working_directory // ""')
  COMMAND=$(echo "$PAYLOAD" | jq -r '.tool_input.command // ""')

  # Extract first argument that looks like a path
  FIRST_PATH=$(echo "$COMMAND" | grep -oE '(\/[^ ]+|\.\/[^ ]+|\.\.\/[^ ]+|[a-zA-Z0-9_./:-]+\.[a-zA-Z0-9]+)' | head -1 || true)

  if [[ -n "$FIRST_PATH" ]]; then
    if [[ "$FIRST_PATH" != /* ]] && [[ -n "$WORKING_DIR" ]]; then
      FIRST_PATH="$WORKING_DIR/$FIRST_PATH"
    fi
    if [[ -d "$FIRST_PATH" ]]; then
      TARGET_DIR="$FIRST_PATH"
    elif [[ -f "$FIRST_PATH" ]]; then
      TARGET_DIR=$(dirname "$FIRST_PATH")
    fi
  fi

  if [[ -z "$TARGET_DIR" ]] && [[ -n "$WORKING_DIR" ]] && [[ -d "$WORKING_DIR" ]]; then
    TARGET_DIR="$WORKING_DIR"
  fi

elif [[ "$TOOL_NAME" == "Read" || "$TOOL_NAME" == "Edit" || "$TOOL_NAME" == "Write" ]]; then
  FILE_PATH=$(echo "$PAYLOAD" | jq -r '.tool_input.file_path // ""')
  if [[ -n "$FILE_PATH" ]]; then
    if [[ -d "$FILE_PATH" ]]; then
      TARGET_DIR="$FILE_PATH"
    else
      TARGET_DIR=$(dirname "$FILE_PATH")
    fi
  fi
fi

[[ -z "$TARGET_DIR" ]] && exit 0
[[ ! -d "$TARGET_DIR" ]] && exit 0

# --- Session dedup file ---
SESSION_ID="${CLAUDE_CODE_SESSION_ID:-default}"
SEEN_FILE="/tmp/ii-agents-injected-${SESSION_ID}"
touch "$SEEN_FILE"

# --- Walk up to .git root, collect uninjected AGENTS.md files (bottom-up) ---
COLLECTED_PATHS=()
COLLECTED_CONTENTS=()
DIR="$TARGET_DIR"
LIMIT=20

while [[ $LIMIT -gt 0 ]]; do
  AGENTS_FILE="$DIR/AGENTS.md"

  if [[ -f "$AGENTS_FILE" ]]; then
    if ! grep -qxF "$AGENTS_FILE" "$SEEN_FILE" 2>/dev/null; then
      echo "$AGENTS_FILE" >> "$SEEN_FILE"
      COLLECTED_PATHS+=("$DIR")
      COLLECTED_CONTENTS+=("$(cat "$AGENTS_FILE")")
    fi
  fi

  if [[ -d "$DIR/.git" ]]; then
    break
  fi

  PARENT=$(dirname "$DIR")
  [[ "$PARENT" == "$DIR" ]] && break
  DIR="$PARENT"
  LIMIT=$((LIMIT - 1))
done

[[ ${#COLLECTED_PATHS[@]} -eq 0 ]] && exit 0

# Reverse to root-first order (broad context before specific)
INJECTED_CONTENT=""
for (( i=${#COLLECTED_PATHS[@]}-1; i>=0; i-- )); do
  INJECTED_CONTENT="${INJECTED_CONTENT}
--- AGENTS.md from ${COLLECTED_PATHS[$i]} ---
${COLLECTED_CONTENTS[$i]}
"
done

jq -n --arg ctx "$INJECTED_CONTENT" '{"additionalContext": $ctx}'
