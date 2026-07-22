---
name: authoring-commands
description: Use when creating a new slash command for the ii plugin, or when an existing /command in the ii plugin produces wrong output, ignores arguments, has the wrong tone, or over-reaches its scope. Covers the full lifecycle — write, test locally, verify it fires, guide the user through a reproducible test, and tune on feedback.
---

# Authoring Slash Commands

A slash command is a markdown file under `commands/` whose body is a prompt Claude runs when the user types `/<filename>`. The user triggers it; the model obeys the body verbatim. **The command body IS a prompt — every word is prompt engineering.**

Plugin path: `${CLAUDE_PLUGIN_ROOT}/`
Commands live in: `${CLAUDE_PLUGIN_ROOT}/commands/<name>.md`

## When to use

- User says "add a `/foo` command", "make a slash command for X"
- Existing command returns vague output, ignores its arguments, has the wrong tone, or tries to do too much
- User reports an edge case in a command's behavior and wants it fixed

## 1. Create

File: `commands/<kebab-name>.md`. Name must be kebab-case — it becomes the slash string.

Minimum viable command (all supported frontmatter fields shown):

```markdown
---
description: One-line purpose shown in the command picker.
argument-hint: "[issue-number] [priority]"   # autocomplete hint — always add when command takes args
model: haiku                                  # haiku | sonnet | opus — always set explicitly
effort: low                                   # low | medium | high | max — match to reasoning demands
allowed-tools: [Bash, Read]                   # pre-approved tool allowlist — keep to 2–5 tools
context: fork                                 # omit unless isolation is needed
agent: general-purpose                        # Explore | Plan | general-purpose — ONLY takes effect when context: fork is set; silently ignored otherwise
paths: ["src/**/*.ts"]                        # glob scope — omit for global commands
disable-model-invocation: false               # true = never auto-loaded; only runs on explicit /name
user-invocable: true                          # false = hidden from / picker
---

You are <role>. The user has invoked /<name> with arguments: $ARGUMENTS

## Task
1. <first concrete step>
2. <second concrete step>
3. <output format>

## Example
Input: `/foo bar baz`
Output:
<expected output shape>
```

**Frontmatter is the command's mode configuration — optimize for token efficiency and determinism.**
Slash commands support a strict subset of skill frontmatter fields. Every field below has a correct answer for a given command. Defaults are not free.

## Frontmatter reference — all supported fields

Every field has a correct answer for a given command. Defaults are not free. Set each deliberately at creation time; re-examine when tuning.

| Field | What it does |
|---|---|
| `description` | One line shown in the `/` picker. Keep it factual and scannable — the picker is a UI, not a retrieval prompt, so prose is wasted tokens. **Always set.** |
| `argument-hint` | Autocomplete hint shown while the user types (e.g. `"[issue-number] [priority]"`). Free token-wise — always include it when the command takes arguments. |
| `model` | Smallest model that can do the job: `haiku` for mechanical commands (formatting, `/commit`); `sonnet` for most work; `opus` only for architecture, planning, or multi-step reasoning. **Always set** — omitting inherits the session model, which is usually wrong. **Use short aliases only** (`haiku`, `sonnet`, `opus`) — full model IDs like `claude-haiku-4-5-20251001` are silently ignored. |
| `effort` | Thinking budget: `low` for deterministic/mechanical steps, `medium` (default) for most work, `high`/`max` only for genuinely reasoning-heavy commands. `max` is Opus-only. **Set explicitly** — high effort on a mechanical command wastes tokens. **Valid values: `low`, `medium`, `high`, `max`** — `minimal` is not valid and will be ignored. |
| `allowed-tools` | Name exactly the tools the command needs (e.g. `[Bash, Read]`). Over-broad allowlists invite scope creep; missing entries cause per-use approval prompts. The right list is usually 2–5 tools. **Always set.** |
| `context` | Set to `fork` to run the command in an isolated subagent (keeps intermediate work out of the parent session). Use when the command does heavy exploration or noisy tool calls. |
| `agent` | Subagent type when `context: fork` — `general-purpose`, `Explore`, `Plan`, or a custom agent name. Set explicitly when a specialized agent matches the work. **Only takes effect when `context: fork` is set — silently ignored without it.** |
| `paths` | Glob patterns restricting when the command auto-activates (e.g. `["src/**/*.ts"]`). Set when the command is domain-specific to avoid loading on unrelated files. |
| `disable-model-invocation` | Set to `true` to prevent the command from being auto-loaded by the router; it will only run when the user explicitly types `/name`. Use for expensive or rarely-needed commands. |
| `user-invocable` | Set to `false` to hide from the `/` picker; the command becomes a background primitive composed by other commands or skills. |

**Fields commands do NOT support** (available on skills only):
- `when_to_use`, `hooks`, `shell`

**Not reachable from inside a command body:** invoking `/model`, setting temperature, persisting session-level changes. Those require a hook.

**Justification rule:** for each non-default field, write one sentence at the top of the command body explaining *why* this value ("Uses `model: haiku` because this command only formats text; `allowed-tools: [Bash]` because it shells out to git and touches nothing else."). If you cannot write that sentence, the setting is wrong.

**Prompt-engineering essentials for command bodies:**
- **Role first.** "You are a release-notes writer" constrains tone before any instruction.
- **Numbered steps**, not prose. Prose invites improvisation.
- **`$ARGUMENTS` is literal** — Claude Code substitutes the text after `/name`. Place it where you want it consumed.
- **One few-shot example** beats three paragraphs of instructions. Show the exact output shape.
- **Explicit scope fence.** "Do not do X" prevents scope creep. Commands should do one thing.
- **No "as we discussed"** — commands run fresh. Assume no prior context.

## 2. Test locally

```bash
cc --plugin-dir ${CLAUDE_PLUGIN_ROOT}
```

In the session, type `/<name> <args>`. Observables:
- Command appears in the `/` picker with your description → file loaded
- Running it produces output that matches the example → prompt works
- `$ARGUMENTS` appears where you placed it → substitution works

If the command doesn't appear in the picker: wrong directory, wrong filename case, or missing frontmatter.

## 3. Verify

Run both:
- **Positive:** `/foo <realistic args>` → output matches the example's shape
- **Negative:** `/foo` with no args → command handles empty `$ARGUMENTS` gracefully (either asks or uses a documented default)

Also verify the command does NOT leak into adjacent workflows — e.g., a `/commit` command should not rewrite unrelated files.

## 4. Guide the user to test

Hand the user this script when you can't run `cc` yourself:

> Open a fresh session:
> ```
> cc --plugin-dir ${CLAUDE_PLUGIN_ROOT}
> ```
> 1. Type `/` and confirm `<name>` appears with description "<description>". Report back: visible or not?
> 2. Run `/<name> <specific test args>`. Paste the first 10 lines of output.
> 3. Run `/<name>` (no args). Paste what happens.

You need all three reports before judging the command.

## 5. Tune on feedback

The edge-case loop, one change per iteration:

1. **Capture** — get the exact invocation and exact output that was wrong
2. **Localize** — match the symptom against the table below
3. **Diff** — propose one minimal edit
4. **Re-test** — rerun Section 4's script
5. **Changelog** — during active tuning, keep a 2-line `<!-- changelog: ... -->` at the bottom of the command file; remove once stable

### Failure taxonomy

| Symptom | Likely field | Fix |
|---|---|---|
| Output is vague or generic | Task steps too broad | Split into numbered concrete steps |
| Ignores the arguments | `$ARGUMENTS` missing or misplaced | Put `$ARGUMENTS` inside the step that should consume it |
| Wrong tone/format | No role or no example | Add "You are <role>" and a few-shot example |
| Does too much (touches unrelated files, rewrites history) | No scope fence | Add explicit "Do not: ..." list |
| Asks clarifying questions | Body not self-contained | Add default behavior for missing info |
| Only works sometimes | Instructions underspecified | Pin exact output shape in the example |
| Frontmatter description wrong in picker | Stale description field | Update frontmatter, reload `cc` |
| Output quality is low for the task type | Wrong `model` or `effort` for the work | Match model/effort to the reasoning demands — see Runtime mode settings |
| Command touches files or calls tools it shouldn't | `allowed-tools` too broad or missing | Constrain in frontmatter; commands do not support `paths`, so the body must also fence scope |
| Command triggers per-use approval prompts on every run | Tool not in `allowed-tools` | Add the specific tools the command needs (keep list minimal) |
| Autocomplete does not hint at arguments | Missing `argument-hint` | Add it; it is free token-wise |
| Command clearly wants `effort`, `paths`, or fork isolation | Wrong primitive type | Rewrite as a skill — those fields only exist there |
| `agent` set but command runs in parent session anyway | `context: fork` missing — `agent` is silently ignored without it | Add `context: fork` alongside `agent:` |
| Command ignores `model:` setting, uses session model instead | Full model ID used (e.g. `claude-haiku-4-5-20251001`) — only aliases work | Use `haiku`, `sonnet`, or `opus` |
| Command ignores `effort:` setting | `effort: minimal` is not valid | Use `low`, `medium`, `high`, or `max` |

### Red flags — stop and re-examine

- You're adding a third paragraph of prose instructions → replace with a numbered list
- You're writing "usually" or "generally" → pin the exact behavior
- You're adding conditional logic for three edge cases → split into two commands
- You're about to tune without a failing invocation in hand → go capture one first

## Cross-references

- `planning-claude-code-plugins` — if you're not sure a command is the right primitive
- `authoring-hooks` — if the user wants the behavior to happen automatically, not on typed invocation
