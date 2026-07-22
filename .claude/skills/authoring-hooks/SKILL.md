---
name: authoring-hooks
description: Use when adding a new hook to the ii plugin, or when an existing ii hook never fires, fires on the wrong event, fires too often, fires but has no effect, or blocks legitimate actions. Covers the full lifecycle — write, test locally, verify matcher + exit contract, guide the user through a reproducible test, and tune on feedback.
---

# Authoring Hooks

A hook is an entry in `hooks/hooks.json` that binds a shell command to a Claude Code event. Unlike skills (suggestions) and commands (user-typed), hooks are **guaranteed** — the harness runs them. If the user said "always" or "every time", it's a hook.

Plugin path: `${CLAUDE_PLUGIN_ROOT}/`
Hooks live in: `${CLAUDE_PLUGIN_ROOT}/hooks/hooks.json`
Hook scripts go in: `${CLAUDE_PLUGIN_ROOT}/scripts/`

## When to use

- User says "every time X happens, do Y", "block X if Y", "auto-format on save"
- A hook never fires, fires at the wrong moment, fires too often, or its side effect doesn't take hold
- The matcher needs to be tightened or loosened in response to an edge case

## 1. Create

`hooks/hooks.json` schema (keyed by event name, each value an array of hook configs). All supported fields shown:

```json
{
  "PreToolUse": [
    {
      "matcher": "Write|Edit",
      "hooks": [
        {
          "type": "command",
          "command": "${CLAUDE_PLUGIN_ROOT}/scripts/guard-edits.sh",
          "timeout": 10,
          "async": false,
          "statusMessage": "Checking edit safety..."
        }
      ]
    }
  ],
  "PostToolUse": [
    {
      "matcher": "Bash",
      "hooks": [
        {
          "type": "command",
          "command": "${CLAUDE_PLUGIN_ROOT}/scripts/log-bash.sh",
          "timeout": 5,
          "async": true,
          "statusMessage": "Logging command..."
        }
      ]
    }
  ]
}
```

Common events: `PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `Stop`, `SessionStart`, `Notification`.

The companion script `scripts/guard-edits.sh`:

```bash
#!/usr/bin/env bash
# Receives the tool call payload on stdin as JSON.
set -euo pipefail
payload=$(cat)
# Inspect $payload, decide whether to allow.
# Exit 0 = allow. Exit 2 = block with stderr shown to model. Other non-zero = error.
exit 0
```

Make it executable: `chmod +x scripts/guard-edits.sh`.

## Frontmatter reference — all supported hook config fields

Hooks have no YAML frontmatter — configuration lives inside the `hooks.json` entry. Every field has a correct answer; defaults are not free. Set each deliberately.

| Field | What it does |
|---|---|
| `type` | Hook execution mode. `command` — runs a shell command (most common); `http` — POSTs the event payload to a URL; `prompt` — sends a prompt to the model; `agent` — dispatches a subagent. **Always set.** |
| `matcher` | Regex (or pipe-separated list) matched against the tool name or event payload. The specificity of this field determines whether the hook fires too often or not at all. **Always set as specifically as possible** — `Write\|Edit` beats `.*`. For `UserPromptSubmit` or `Stop`, omit (no matcher needed). |
| `timeout` | Seconds before the hook is cancelled. **Always set** for `command` hooks — without a cap, a hanging script blocks the model indefinitely. Typical: 5–30 s. Set lower for blocking hooks; higher for async post-processing. |
| `async` | Set to `true` to run the hook in the background (fire-and-forget). Use for non-blocking post-processing (logging, metrics, notifications). Blocking hooks (`PreToolUse` guards) must be synchronous — do not set `async: true` on them. |
| `statusMessage` | Custom spinner message shown in the UI while the hook runs. Omitting gives a generic "Running…". **Always set** for hooks that take more than ~1 s — the user needs to know what is happening. Keep it under 40 chars. |
| `command` | (type: command) Shell command or script path to execute. Use `${CLAUDE_PLUGIN_ROOT}` for portable paths. **Always set** when type is `command`. |
| `url` | (type: http) Endpoint to POST the event payload to. Set only for `type: http` hooks. |
| `headers` | (type: http) HTTP headers to include (e.g. auth tokens). Set only for `type: http` hooks. |

**Guidance: set every field deliberately at creation time.**
- `type` — pick the right execution mode; `command` is the default but `agent` is appropriate when the hook needs model reasoning.
- `matcher` — start specific, widen only on a concrete miss. A too-broad matcher (e.g. `.*`) turns every tool call into a hook trigger.
- `timeout` — always set. A missing timeout is a latent reliability bug.
- `async` — decide consciously: blocking or background? The default is synchronous.
- `statusMessage` — always set for hooks visible to the user. Silent spinners cause confusion.

**Prompt-engineering essentials for hooks:**
- Hooks are mostly regex + shell, not prompts — BUT if the hook's stderr is shown to the model (blocking exit), **that stderr IS a prompt**. Write it as one: state the violation, state the fix, in one short sentence.
- If the hook script itself invokes Claude (e.g., via `cc -p`), apply prompt-engineering discipline to the script's prompt: self-contained, output contract, token cap.
- The `matcher` field is also a classifier — keep it specific.

## 2. Test locally

```bash
cc --plugin-dir ${CLAUDE_PLUGIN_ROOT}
```

Trigger the event the hook binds to. Observables:
- The hook's side effect occurs (file created, log line written, tool call blocked)
- For blocking hooks, the model receives stderr and adjusts
- For non-blocking hooks, the tool call continues

**Sanity check:** add `echo "HOOK FIRED: $(date)" >> /tmp/ii-hook-trace.log` at the top of the script during development so you can prove it ran.

If the hook doesn't fire at all: wrong event name, matcher doesn't match, script not executable, or JSON syntax error in `hooks.json` (the harness fails silently on malformed config — validate with `jq . hooks/hooks.json`).

## 3. Verify

- **Positive:** perform the exact action the matcher targets → hook fires (check the trace log)
- **Negative:** perform an adjacent action the matcher should NOT target → hook does not fire
- **Exit contract:** blocking case exits 2 with stderr; allow case exits 0; error case exits non-zero-non-2 and is surfaced as an error
- **Idempotence:** running the same action twice doesn't compound side effects unexpectedly

## 4. Guide the user to test

> Open a fresh session:
> ```
> cc --plugin-dir ${CLAUDE_PLUGIN_ROOT}
> ```
> 1. Do: `<exact action the hook should catch>`. Report: did the hook fire? Paste any stderr the model received. Also paste `tail -5 /tmp/ii-hook-trace.log`.
> 2. Do: `<similar action the hook should NOT catch>`. Report: did the hook fire? (should not)
> 3. If blocking: report whether the model adjusted its behavior after seeing stderr.

## 5. Tune on feedback

One change per iteration. Keep a `# changelog:` comment at the top of `hooks.json` (or in the script) during active tuning.

### Failure taxonomy

| Symptom | Likely cause | Fix |
|---|---|---|
| Never fires | Wrong event name, or matcher regex doesn't match | Check exact event name; test regex against real tool names |
| Fires too often | Matcher too loose | Anchor regex; add specificity (e.g., `Edit` not `.*Edit.*`) |
| Fires but has no effect | Exit code / stdout contract wrong for the event | Check event's contract: which exit codes block? which stdout channels are read? |
| Fires but script errors | Script not executable, missing shebang, path typo | `chmod +x`; use `${CLAUDE_PLUGIN_ROOT}` for portable paths |
| Blocks legitimate actions | Matcher too broad OR logic too strict | Narrow matcher first; relax logic second |
| Model ignores blocking stderr | Stderr unclear or contradictory | Rewrite as one short sentence: violation + fix |
| `hooks.json` ignored entirely | JSON syntax error | `jq . hooks/hooks.json` to validate |
| Fires on every session start unexpectedly | Hooked `SessionStart` when you meant another event | Re-check event name |

### Red flags — stop and re-examine

- The matcher is `.*` → you almost certainly want something specific
- The script has no trace log during development → you can't tell if it's firing
- You're writing a hook for a suggestion, not a guarantee → should be a skill instead
- You're tuning without knowing whether the hook fired or not → add the trace log first
- You're about to widen the matcher "just in case" → tighten instead; hooks that fire too often are worse than hooks that miss

## Cross-references

- `planning-claude-code-plugins` — deciding hook vs. skill ("always" → hook, "should usually" → skill)
- `authoring-subagents` — if the hook script calls Claude, the subagent rules apply to that call
- `update-config` — for global settings.json hooks (not plugin hooks)
