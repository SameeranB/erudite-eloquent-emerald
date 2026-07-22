---
name: authoring-skills
description: Use when creating a new skill for the ii plugin, or when an existing ii skill never triggers on relevant phrases, triggers on unrelated phrases, triggers but is ignored, or triggers but the model improvises instead of following it. Covers the full lifecycle — write, test locally, verify discovery and execution, guide the user through a reproducible test, and tune on feedback.
---

# Authoring Skills

A skill is a model-invoked technique: a `SKILL.md` file under `skills/<name>/` that Claude loads when its `description` matches the current task. Unlike commands (typed) or hooks (event-fired), skills are **retrieved by a classifier reading the description** — so the description is not advertising copy, it is a retrieval prompt.

Plugin path: `${CLAUDE_PLUGIN_ROOT}/`
Skills live in: `${CLAUDE_PLUGIN_ROOT}/skills/<name>/SKILL.md`

For deep skill mechanics also see `superpowers:writing-skills`. This skill is the ii-flavored, tune-focused companion.

## When to use

- User says "write a skill for X", "make a skill that teaches Claude to do Y"
- An existing ii skill isn't firing, is over-firing, or fires but is ignored
- The user describes an edge case and wants the skill updated to handle it

## 1. Create

**Always write to project scope.** Skills MUST be created at the absolute path:
`${CLAUDE_PLUGIN_ROOT}/skills/<kebab-name>/SKILL.md`

Never write skills to user scope (`~/.claude/skills/`) or any other location. All skills belong in the ii plugin directory.

Directory: `skills/<kebab-name>/SKILL.md`. Minimum viable skill:

```markdown
---
name: <name>                            # kebab-case, ≤64 chars; defaults to directory name
description: Use when <concrete triggers and symptoms, no workflow summary>.
when_to_use: <optional extra trigger context — appended to description for routing>
argument-hint: <optional autocomplete hint, e.g. "[issue-number]">

# Invocation / visibility
disable-model-invocation: false         # true = only invoked manually by /name, never auto-loaded
user-invocable: true                    # false = background knowledge only, hidden from / picker

# Runtime — see "Runtime mode settings" below
model: <alias>                          # haiku | sonnet | opus — match to work
effort: <low|medium|high|max>           # thinking budget; max is Opus-only
allowed-tools: [...]                    # pre-approved tool allowlist
paths: ["src/**/*.ts"]                  # glob scope; skill only auto-loads on matching files

# Isolation
context: fork                           # run in an isolated subagent
agent: general-purpose | Explore | Plan # subagent type — ONLY takes effect when context: fork is set; silently ignored otherwise
shell: bash                             # bash | powershell for `!command` blocks

# Optional lifecycle
hooks: { ... }                          # skill-scoped hooks
---

# <Title>

One-paragraph overview stating the core principle.

## When to use
- Bullet symptoms/situations
- When NOT to use

## Procedure
1. Imperative step
2. Imperative step
3. Imperative step

## Quick reference
| Situation | Action |
|---|---|

## Common mistakes
- What goes wrong → fix
```

**Frontmatter is the skill's mode configuration — optimize for token efficiency and determinism.**
Every field below has a correct answer for a given skill. Defaults are not free. Pick deliberately at creation time; re-examine when tuning.

**Discovery & routing (affect whether the skill loads, and how much context it costs):**
- `name` — kebab-case, ≤64 chars. Defaults to directory name; set explicitly so renames do not silently change routing.
- `description` — the retrieval prompt. Concrete triggers, no workflow summary. Hard cap ~1,536 chars combined with `when_to_use` — every character is read by the router on every turn, so be terse.
- `when_to_use` — optional extra trigger context, appended to `description` for routing. Use only when `description` is at its ceiling and still under-specifies.
- `argument-hint` — autocomplete hint (e.g. `[issue-number]`). Free token-wise; add it whenever the skill takes arguments.
- `paths` — glob scope. **Biggest token-efficiency lever:** a skill with `paths: ["src/**/*.ts"]` only auto-loads when matching files are in play. Always scope if the skill is domain-specific.
- `disable-model-invocation: true` — excludes the skill from auto-routing entirely; only runs on explicit `/name`. Use for expensive or rarely-needed skills you do not want consuming router budget.
- `user-invocable: false` — hides from `/` picker; skill becomes background knowledge the model can load but users cannot type. Use for shared helpers composed by other skills.

**Runtime — match to the work, not the default:**
- `model` — smallest that can do the job. `haiku` mechanical, `sonnet` most work, `opus` architecture/ambiguous planning/multi-step reasoning. Omitting inherits parent; for specialized skills that is usually wrong. **Use short aliases only** (`haiku`, `sonnet`, `opus`) — full model IDs like `claude-haiku-4-5-20251001` are silently ignored and the session model is used instead.
- `effort` — `low` deterministic/mechanical, `medium` (default) most, `high`/`max` only for genuinely reasoning-heavy work. `max` is Opus-only. **Valid values: `low`, `medium`, `high`, `max`** — `minimal` is not valid and will be ignored. High effort on a mechanical skill wastes tokens; low effort on a reasoning skill silently underperforms.
- `ultrathink` keyword in body — triggers extended thinking alongside `effort: max`. Do not cargo-cult onto simple skills.

**Determinism — constrain the blast radius:**
- `allowed-tools` — name exactly the tools the skill needs. Over-broad allowlists invite off-task behavior; missing entries cause per-use approval prompts. A read-only research skill should not have Write/Edit; a code-modifying skill should not have WebFetch. The right allowlist is usually 2–5 tools, not "everything".
- `paths` — doubles as a determinism constraint: the skill cannot route on unrelated files.
- `shell` — `bash` (default) or `powershell` for `!command` execution blocks. Set explicitly if the skill executes shell so cross-platform intent is clear.

**Arguments** — use `$ARGUMENTS` to capture everything the user types after the skill name. In `!` blocks, split with `read -r FIRST REST <<< "$ARGUMENTS"` to get positional parts. `${1}` does NOT work in skills — only `$ARGUMENTS` and env vars resolve.

**`!` execution block syntax** — shell commands run before the model's first turn. Two forms:

Inline (single command, output replaces the marker):
```
!`git branch --show-current`
```

Multi-line block (all lines run as one shell script, output replaces the block):
````
```!
git status --short
node --version
```
````

The output is inlined into the model's starting context — the model sees the result, not the command. Use for setup work that must happen before the first model turn (e.g. loading a pipeline state, running a validator). Do NOT use bare `!command` lines (no backticks) — that syntax does not execute.

**Isolation — keep parent context clean:**
- `context: fork` — run the skill in an isolated subagent. Use when the skill's intermediate work (exploration, verification, large search, noisy tool output) should not pollute the parent session. The result returns; the intermediate tokens stay in the fork.
- `agent` — when `context: fork`, pick the subagent type: `general-purpose`, `Explore`, `Plan`, or a custom agent. Defaults to `general-purpose`; override when a specialized agent matches the work.

**Lifecycle:**
- `hooks` — skill-scoped hooks. Use when the skill needs PreToolUse / PostToolUse enforcement that should not exist outside it.

**Not reachable from inside a skill body:** invoking `/model` or `/effort`, changing temperature, persisting session-level changes. Those require a hook.

**Justification rule:** for each non-default field, write one sentence at the top of the skill body explaining *why* this value ("This skill uses `paths: [\"tests/**\"]` because it only edits test files; `context: fork` because verification output is noisy."). If you cannot write that sentence, the setting is wrong — either remove it or fix it.

**Prompt-engineering essentials for skill bodies:**
- **The `description` field is a retrieval prompt**, not a summary of the skill body. Start with "Use when…", list concrete triggers and symptoms, do NOT summarize the procedure. (If the description summarizes the workflow, Claude follows the description and skips the body.)
- **Imperative verbs in the body** — "Do X", not "X can be done".
- **Negative scope.** Include "Do not use for …" when the description risks over-triggering.
- **One worked example** is worth ten abstract paragraphs.
- **Self-contained.** Skill body shouldn't depend on parent conversation context.
- **Keep it short.** Model attention degrades at length; put the core procedure in the first screen.

## 2. Test locally

```bash
cc --plugin-dir ${CLAUDE_PLUGIN_ROOT}
```

Two things must be verified, in order:
1. **Discovery** — does the skill load when the description should match?
2. **Execution** — once loaded, does the model follow it?

Type a phrase matching the description. Observables:
- Skill tool is invoked with `skill: <name>` → discovered
- Subsequent model behavior follows the body → execution works

If discovery fails, execution is irrelevant — fix discovery first.

## 3. Verify

- **Positive trigger:** phrase clearly matching the description → skill loads
- **Negative trigger:** adjacent phrase that should NOT match → skill does NOT load
- **Execution:** in a positive case, the model performs the procedure, not an improvised approximation
- **Edge trigger:** the exact phrase from the user's failing case → loads

## 4. Guide the user to test

> Open a fresh session:
> ```
> cc --plugin-dir ${CLAUDE_PLUGIN_ROOT}
> ```
> 1. Ask: "<phrase that should match>". Report: did Claude invoke the `<name>` skill? Paste the Skill tool call line.
> 2. Ask: "<phrase that should NOT match>". Report: did Claude invoke it anyway?
> 3. In case 1, paste the first response — did the model follow the procedure or improvise?

You need all three reports. Fixing discovery without execution (or vice versa) wastes iterations.

## 5. Tune on feedback

One change per iteration. Keep a 2-line `<!-- changelog: ... -->` at the bottom during active tuning.

### Failure taxonomy

| Symptom | Likely field | Fix |
|---|---|---|
| Never triggers | Description too narrow, abstract, or missing "Use when" | Add concrete triggers from the failing phrase |
| Over-triggers (fires when irrelevant) | Description too broad | Narrow scope and/or add "Do not use for..." |
| Triggers but model ignores the body | Body lacks imperative verbs / procedure | Rewrite as numbered imperatives |
| Triggers but model improvises | Body too abstract | Add a concrete worked example |
| Description summarizes workflow — Claude skips body | Description is a summary, not a trigger | Strip procedure from description; keep only "Use when" |
| Fires on the right phrase but wrong intent | Description conflates symptoms with tools | Describe the problem, not the technology |
| Loads but burns context with no benefit | Skill too long / too abstract | Cut to one screen, put procedure first |
| Runs but output quality is low for the task type | Wrong `model` or `effort` for the work | Match model/effort to the reasoning demands — see Runtime mode settings |
| Skill edits files it shouldn't, or calls tools it shouldn't | `allowed-tools` / `paths` too broad or missing | Constrain in frontmatter, do not rely on the body to stop it |
| Parent session context balloons when skill runs | Skill should be `context: fork` but isn't | Add `context: fork` if the intermediate work is not needed upstream |
| Skill auto-loads on irrelevant tasks, eating router budget | Missing `paths` scope, or `description` too broad | Add `paths` glob; if truly manual-only, `disable-model-invocation: true` |
| Skill triggers per-use approval prompts on every run | Tool not in `allowed-tools` | Add the specific tools the skill needs (keep list minimal) |
| Forked skill picks wrong subagent type | `agent` not specified | Set `agent: Explore` / `Plan` / custom to match the work |
| `agent` set but skill runs in parent session anyway | `context: fork` missing — `agent` is silently ignored without it | Add `context: fork` alongside `agent:` |
| Skill ignores `model:` setting, uses session model instead | Full model ID used (e.g. `claude-haiku-4-5-20251001`) — only aliases work | Use `haiku`, `sonnet`, or `opus` |
| Skill ignores `effort:` setting | `effort: minimal` is not valid | Use `low`, `medium`, `high`, or `max` |
| `description` + `when_to_use` overflow the 1,536 char router budget | Too much narrative in the retrieval prompt | Strip prose, keep concrete triggers only |

### Red flags — stop and re-examine

- Your description says "This skill does X" → rewrite as "Use when X"
- Your description lists 10 triggers → you may need two skills
- The body opens with history/rationale → move it below the procedure
- You're tuning the description without a concrete failing phrase in hand → go capture one
- You're about to add a sixth bullet to "when to use" — consider splitting the skill

## Cross-references

- `superpowers:writing-skills` — full skill-file mechanics, TDD for skills
- `planning-claude-code-plugins` — deciding whether the primitive should be a skill vs. command/hook
- All other `authoring-*` skills in ii — this skill is used to tune them
