---
name: authoring-subagents
description: Use when creating a new subagent for the ii plugin, or when an existing subagent in the ii plugin asks clarifying questions instead of running, returns prose when you wanted structured output, uses the wrong tools, or burns excessive tokens. Covers the full lifecycle — write, test locally, verify it dispatches correctly, guide the user through a reproducible test, and tune on feedback.
---

# Authoring Subagents

A subagent is a markdown file under `agents/` that defines a specialized Claude instance the main agent dispatches via the Agent tool. It runs in a **fresh context window** — it sees none of the parent conversation. Every subagent prompt must be self-contained.

Plugin path: `${CLAUDE_PLUGIN_ROOT}/`
Agents live in: `${CLAUDE_PLUGIN_ROOT}/agents/<name>.md`

## When to use

- User says "make a subagent for X", "I want a specialized reviewer/researcher/tester"
- Existing subagent asks questions, returns the wrong shape, picks wrong tools, or uses too many tokens
- The main agent needs to offload heavy research so findings come back compressed

## 1. Create

File: `agents/<kebab-name>.md`. Minimum viable subagent (all supported frontmatter fields shown):

```markdown
---
name: <kebab-name>                          # unique identifier; required; used by agent: field on commands/skills
description: |
  Use when <concrete situation>. Dispatched by the main agent to <purpose>.
  <example>Ask: "review the auth module for security issues"</example>
model: haiku                                # haiku | sonnet | opus — always set explicitly
effort: low                                 # low | medium | high | max — match to reasoning demands
tools: [Read, Grep, Glob]                   # explicit allowlist — keep to 2–5 tools; never list everything
disallowedTools: []                         # blocklist — use when inheriting a broad tool set
maxTurns: 20                                # hard ceiling on turns — always set for exploration subagents
color: blue                                 # display color — cosmetic, but useful in multi-agent views
isolation: worktree                         # omit unless subagent makes destructive/exploratory file changes
skills: []                                  # skills to preload — keep list short; each costs tokens
memory: []                                  # memory files to load — paths relative to plugin root
---

# Role
You are <role>. You run in isolation — you have NO memory of the caller's conversation.

# Input contract
You will receive a task description containing: <fields>.

# Procedure
1. <step>
2. <step>
3. <step>

# Output contract
Respond with ONLY the following, nothing else:

```
<exact output shape>
```

# Constraints
- Do not: <forbidden actions>
- Token cap: report in under <N> words
```

## Frontmatter reference — all supported fields

Every field has a correct answer for a given subagent. Defaults are not free. Set each deliberately at creation time; re-examine when tuning.

| Field | What it does |
|---|---|
| `name` | Unique kebab-case identifier used when the parent dispatches via `agent: <name>`. **Required.** Keep it short and verb-noun: `code-reviewer`, `test-runner`. |
| `description` | When-to-dispatch prompt read by the router. **Required.** Start with "Use when…" and list concrete symptoms. Include `<example>` blocks for edge-case disambiguation. This is a retrieval prompt, not a summary. |
| `model` | Smallest model that can do the job: `haiku` for mechanical subagents (extract, format, classify); `sonnet` for most; `opus` for architecture-level reasoning or ambiguous multi-step planning. **Always set** — omitting inherits the parent, which is usually wrong for a specialized subagent. |
| `effort` | Thinking budget: `low` for deterministic steps, `medium` (default) for most work, `high`/`max` only for genuinely reasoning-heavy subagents. `max` is Opus-only. High effort on a mechanical subagent wastes tokens. **Set explicitly.** |
| `tools` | Allowlist of tools the subagent may call (e.g. `[Read, Grep, Glob]`). Too many tools → subagent wanders. Too few → it can't complete the task. Start minimal; widen only on a concrete failure. **Always set.** |
| `disallowedTools` | Blocklist that overrides `tools`. Use when a base subagent type grants broad access but one or two tools must be prohibited (e.g. `[Write, Edit]` for a read-only researcher). Set when relevant. |
| `maxTurns` | Max turns before the subagent returns control. Set a hard ceiling on long-running subagents to prevent runaway loops. Typical range: 10–50. **Always set for research/exploration subagents.** |
| `color` | Display color in the UI (e.g. `blue`, `green`, `red`). Cosmetic — no routing effect. Set for visual distinction in multi-agent workflows. |
| `isolation` | Set to `worktree` to run the subagent in an isolated git worktree. Use when the subagent makes destructive or exploratory file changes that must not touch the parent worktree. |
| `skills` | Skills to preload into the subagent's context. List skill names the subagent should always have available (e.g. `[authoring-commands]`). Use sparingly — each skill costs tokens in the subagent's context. |
| `memory` | Memory files to load into the subagent's context. Path list relative to the plugin root. Use when the subagent needs persistent facts (e.g. project conventions) that are not in the task description. |

**Justification rule:** for each non-default field, add a one-sentence comment in the agent body explaining *why* this value ("Uses `model: haiku` because this subagent only reformats JSON; `maxTurns: 20` because deep search loops are expected but must be bounded."). If you cannot write that sentence, the setting is wrong.

**Prompt-engineering essentials for subagent bodies:**
- **Self-contained framing.** No "as we discussed", "continue the refactor", "the usual format". The subagent has no context.
- **Explicit tool allowlist.** Too many tools → subagent wanders. Too few → it can't do the job. Start minimal; widen on feedback.
- **Output contract is mandatory.** Without it, you get prose. Specify the exact shape in a fenced block.
- **Token cap.** "Report in under 200 words" prevents runaway investigations.
- **Role + input contract + procedure + output contract + constraints.** Five sections, in that order.

## 2. Test locally

```bash
cc --plugin-dir ${CLAUDE_PLUGIN_ROOT}
```

Dispatch the subagent from a session: ask the main agent to do something that matches the subagent's description, or invoke Agent tool directly. Observables:
- Agent tool shows `subagent_type: <name>` → discovered
- Result comes back matching the output contract → prompt works
- No clarifying questions fired back up → prompt is self-contained

## 3. Verify

- **Positive:** give the parent a task clearly matching the subagent's description → it dispatches
- **Negative:** give the parent a task NOT matching → it does not dispatch (prevents over-use)
- **Output shape:** result parses cleanly against the contract
- **Token budget:** result length within the declared cap

## 4. Guide the user to test

> Open a fresh session:
> ```
> cc --plugin-dir ${CLAUDE_PLUGIN_ROOT}
> ```
> 1. Ask: "<task phrase that should match the subagent>". Report: did the main agent dispatch a subagent with type `<name>`?
> 2. Paste the subagent's full returned result.
> 3. Ask: "<task phrase that should NOT match>". Report: was `<name>` dispatched? (it should not be)

## 5. Tune on feedback

One change per iteration. During active tuning keep a 2-line `<!-- changelog: ... -->` at the bottom of the agent file.

### Failure taxonomy

| Symptom | Likely field | Fix |
|---|---|---|
| Agent asks clarifying questions back up | Prompt not self-contained | Move required context into the input contract |
| Returns prose when you wanted JSON/table | Missing output contract | Add a fenced "respond with ONLY" block |
| Uses wrong tool / can't complete task | Tool allowlist wrong | Narrow or widen `tools` field |
| Burns excessive tokens | No cap | Add "report in under N words" |
| Never dispatched when it should be | Description too narrow or abstract | Rewrite description as "Use when <concrete symptom>" |
| Dispatched when it should NOT be | Description too broad | Add "Do not use for..." negative scope |
| Hallucinates facts about parent context | Subagent reading "as we discussed" | Strip every reference to parent conversation |
| Result mixes analysis + commentary | Output contract leaky | Add "Respond with ONLY X, no preamble" |

### Red flags — stop and re-examine

- The prompt says "you already know" or "continue where you left off" → rewrite, subagent has no memory
- You're listing every tool "just in case" → narrow
- The output contract says "a summary" without structure → pin the exact shape
- You're about to tune without the failing transcript in hand → go capture it first

## Cross-references

- `planning-claude-code-plugins` — if you're unsure whether the work belongs in a subagent vs. a command or skill
- `authoring-commands` — if the user wants to invoke this directly, not have the main agent decide
