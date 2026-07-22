---
name: authoring-pipelines
description: Use when the user asks to create, edit, or review an ii pipeline YAML file under .ii/pipelines/. Covers authoring structure, structural validation via validate-pipeline, and the hand-off to the user for running the pipeline.
---

# Authoring ii Pipelines

An ii pipeline is a YAML file at `.ii/pipelines/<name>.pipeline.yaml` that sequences Claude Code primitives (procedures, subagents, skills, commands) plus structural `input` / `display` steps. Pipelines are validated structurally by `validate-pipeline.py` and executed by the `pipeline-run` skill.

Canonical references — consult these before authoring anything:
- Schema spec: `docs/superpowers/specs/2026-04-14-ii-pipeline-schema-design.md`
- JSON Schema: `schemas/pipeline.schema.json`
- Runner spec (read-only — the runner is not your concern when authoring): `docs/superpowers/specs/2026-04-14-ii-pipeline-runner-design.md`

## When to use

Use this skill when the user wants to:
- Create a new pipeline from scratch (often kicked off by the `pipeline-new` skill).
- Add, remove, or reorder steps in an existing pipeline.
- Add a `context:` narrowing block to a `subagent` or `skill` step.
- Diagnose a pipeline that `validate-pipeline` rejects.

Do NOT use this skill when the user asks about:
- Executing a pipeline — that's the `pipeline-run` skill.
- Writing a new primitive (subagent, skill, command, procedure) — those have dedicated `authoring-*` skills.
- UI rendering of pipelines on the Composer canvas — Phase 2 work.

## 1. Create

A pipeline file has three required top-level fields and a `steps:` array. Start from the minimal shape and grow it:

```yaml
name: <stem-matches-filename>
version: 1
description: "One sentence: what does this pipeline do?"
steps:
  - id: first_step
    type: display
    message: "Replace me."
```

### Rules the schema enforces

- `name` must match `^[a-z0-9][a-z0-9-]*$` and equal the filename stem (e.g. `feature-scaffold` → `feature-scaffold.pipeline.yaml`).
- `version` is an integer ≥ 1. Bump in place on edits.
- Every step has a unique `id` matching `^[a-z_][a-z0-9_]*$`.
- `type` is one of: `procedure`, `subagent`, `skill`, `command`, `input`, `display`.
- `context:` blocks are allowed only on `subagent` and `skill` steps, and only with the sub-fields `allowed-tools`, `paths`, `mcp`. Never `model`, `effort`, `hooks`, `memory`.
- `display: true` on any step causes the runner to narrate the step's result to the user (in plain language) before advancing to the next step. Omit it for steps where silent execution is fine.

### Step-type cheat sheet

| Type | Required fields | Optional fields | Outputs model |
|---|---|---|---|
| `procedure` | `procedure` (name) | `display: true` | auto: `stdout`, `stderr`, `exit_code` |
| `subagent` | `subagent` (name), `prompt` | `display: true` | declared via `outputs: [...]` |
| `skill` | `skill` (name), `prompt` | `display: true` | declared via `outputs: [...]` |
| `command` | `command` (e.g. `/spec:create`) | `display: true` | auto: `stdout` |
| `input` | `kind` (`text`/`select`), `key`, `message` (+ `options` when `kind: select`) | — | auto: the field named by `key` |
| `display` | `message` | — | — |

### Variable interpolation

Pipelines use CC-native `${VAR}` with an ii extension `${steps.<id>.<field>}` for step outputs. The runner resolves these at dispatch time; you just write them.

- `$ARGUMENTS`, `$1`, `$2`, `$ARGUMENTS[N]` — pipeline invocation args.
- `${steps.<id>.<field>}` — a prior step's output. If `<field>` is undeclared the reference resolves to empty string; if declared-but-missing the runner fails the step.
- `${II_PIPELINE_DIR}`, `${II_PIPELINE_NAME}`, `${II_PIPELINE_VERSION}`, `${CLAUDE_PROJECT_DIR}`, `${CLAUDE_SESSION_ID}`, `${CLAUDE_PLUGIN_ROOT}` — built-ins.

### Control flow

- Default is linear fall-through. Add `next: <other_id>` to override.
- Add `on_fail: <id>` (or `on_fail: self` for retry) for failure branching.
- `maxRetries: N` applies before `on_fail` fires.
- `condition: '${steps.x.exit_code} == "0"'` — `==` and `!=` only in v1, no `&&`/`||`.
- `maxSteps` on the pipeline (default 50) caps total step executions.

### Primitive → step binding

A step references an *existing* primitive by name. **Author the primitive first**, then reference it. If the primitive needs to exist and doesn't, stop and ask the user to create it (via the relevant `authoring-*` skill) before continuing.

## 2. Test locally

After writing the file, validate it immediately:

```bash
uv run ${CLAUDE_PLUGIN_ROOT}/primitives/procedures/validate-pipeline.py .ii/pipelines/<name>.pipeline.yaml
```

Exit 0 and stdout `OK` → the file is structurally sound.
Exit 2 → read the stderr. It names the field and the violation. Fix in place.
Exit 1 → internal error (YAML parse failure, schema missing). Don't keep authoring; figure out the tooling problem first.

The validator does NOT check:
- whether the referenced primitives exist on disk
- whether `context:` narrowing actually narrows the primitive's frontmatter (that's Phase 3, `check-pipeline-narrowing`)
- whether `${...}` references resolve at runtime

So a file that validates can still fail at run time — this is expected for Phase 1.

## 3. Verify

Before handing back to the user, verify by inspection:

- [ ] File lives at `.ii/pipelines/<name>.pipeline.yaml` and `name:` matches the stem.
- [ ] Every referenced primitive exists. Check `agents/<name>.md` for subagents, `skills/<name>/SKILL.md` for skills, `commands/<path>.md` for commands, `.claude/primitives/procedures/<name>.py` (user-scope) or `<plugin-root>/primitives/procedures/<name>.py` (plugin-shipped) for procedures.
- [ ] Every `${steps.<id>.<field>}` references a step that runs before the reference point (either via linear order or via `next:`/`on_fail:` arrival) and declares the field in its `outputs:` list (or the field is auto-exposed for its type).
- [ ] The pipeline has at least one terminal path — a step with no `next:` that is reachable and is the end of the array or has all downstream steps gated by `condition:`.
- [ ] `validate-pipeline.py` exits 0.

## 4. Guide the user to test

Once the pipeline validates, the user still needs to drive execution. For Phase 1 (pre-runner), the instructions are:

1. Inspect the file: `cat .ii/pipelines/<name>.pipeline.yaml`.
2. Validate: `uv run ${CLAUDE_PLUGIN_ROOT}/primitives/procedures/validate-pipeline.py .ii/pipelines/<name>.pipeline.yaml`.
3. Dry-trace by hand: walk the steps array, resolving `condition:` and `next:` manually, to convince yourself the happy path terminates and the failure branches land somewhere sensible.
4. Use the `pipeline-run` skill to execute the pipeline: invoke it with `<name> <args>`.

## 5. Tune on feedback

Pipelines are tuned by the same evolution loop the vision describes: run → observe → adjust. Until the runner lands, tuning is limited to structural refinement. When the user reports a problem:

- "It didn't validate." → Rerun the validator, read the stderr, fix the one offending field. Don't restructure; one fix per iteration.
- "A referenced primitive doesn't exist." → Stop; route the user to the appropriate `authoring-*` skill to author it first.
- "I want this step to be narrower than the primitive." → Add a `context:` block with the tightest `allowed-tools` / `paths` / `mcp` subset that still lets the step do its job. Never copy the primitive's full allowlist into `context:` — that defeats the purpose.
- "I want to branch on a result." → Use `condition:` on downstream steps or `next:` overrides. Keep expressions to simple `==`/`!=` until v2 lands.
- "I want to loop until success." → Use `on_fail: self` with `maxRetries: N`, or jump backward with `next:` after a gate step. `maxSteps` will still bound the total.

Every tuning pass bumps `version:` by one. Git keeps the history.
