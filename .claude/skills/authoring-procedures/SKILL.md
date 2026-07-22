---
name: authoring-procedures
description: Use when creating a new procedure for a project that uses the ii plugin, or when an existing procedure has broken determinism guarantees, undeclared side effects, flaky exit codes, or its uv run contract is wrong. Covers the full lifecycle — write, test locally, verify the contract, guide the user through a reproducible test, and tune on feedback. Do not use for "write me a Python script" requests unconnected to the ii primitive system.
---

# Authoring Procedures

A procedure is a **deterministic `uv` Python script** that runs outside the model. It has no LLM calls, no hidden nondeterminism, and no side effects beyond those declared in its docstring. Procedures exist for workflow steps where the model must not decide anything — only execute.

Plugin path: `${CLAUDE_PLUGIN_ROOT}/`

**Procedure locations (two kinds):**
- **Shipped plugin procedures** live in the plugin repo at `<plugin-root>/primitives/procedures/<name>.py` and are referenced at runtime as `$CLAUDE_PLUGIN_ROOT/primitives/procedures/<name>.py`.
- **Consumer/user-authored procedures** live in the consumer project at `.claude/primitives/procedures/<name>.py` (user-scope convention, matching `.claude/skills/`, `.claude/agents/`).

This skill's scaffold guidance targets the consumer/user-scope path by default. If you are authoring a procedure to ship with the ii plugin itself, place it under `<plugin-root>/primitives/procedures/` instead.

## When to use

- User says "add a procedure for X", "write a deterministic step that does Y"
- An existing procedure has flaky output, undeclared network access, or exits with the wrong code
- A hook script or subagent calls out to Python and the logic is growing complex enough to test in isolation
- The user wants a step they can run in CI without a model

Do **not** use for:
- General Python scripting unconnected to the ii primitive system
- Steps where the model needs to reason about variable input — use a skill or subagent instead

## 1. Create

**File location:** `.claude/primitives/procedures/<name>.py` in the project root. One file per procedure.

**Required shape — copy this header, fill in the blanks:**

```python
"""
<One-sentence purpose.>

Inputs:  CLI args: <arg1 — description>. Stdin: <JSON shape, or "none">.
Outputs: stdout — <plain text | JSON>. stderr — human-readable logs only.
Exit codes:
  0  Success.
  1  Runtime error (unexpected failure).
  2  Usage error — bad or missing arguments.
  <N>  <Additional code if needed.>
"""

# /// script
# requires-python = ">=3.11"
# dependencies = ["<dep>==<pin>"]
# ///
```

## Metadata reference — `# /// script` block fields (PEP 723)

Procedures have no YAML frontmatter. Metadata lives in an inline `# /// script` comment block that `uv` reads automatically. Every field has a correct answer; set each deliberately.

| Field | What it does |
|---|---|
| `requires-python` | Minimum Python version constraint (e.g. `">=3.11"`). **Always set.** Pick the oldest version the procedure genuinely needs — being too permissive risks silent incompatibility; too strict blocks valid environments. |
| `dependencies` | List of third-party packages with **pinned versions** (e.g. `["rich==13.7.1", "httpx==0.27.0"]`). **Always pin** — unpinned deps break determinism across runs and environments. List only what the file directly imports; do not add transitive deps manually. |

```python
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "rich==13.7.1",
#   "httpx==0.27.0",
# ]
# ///
```

**Guidance: set both fields deliberately at creation time.**
- `requires-python` — check the actual Python features used (e.g. `match` requires 3.10+, `tomllib` requires 3.11+). Do not default to `>=3.8` without checking.
- `dependencies` — pin to exact versions (`==`) for reproducibility. Use `uv add --script <file> <package>` to add a dep and auto-pin; do not guess version numbers by hand.

**Rules that every procedure must satisfy:**

- **Inputs:** CLI args and/or stdin JSON. No reads from env beyond what is declared in the docstring.
- **Outputs:** stdout is the primary data channel — plain text or JSON, declared in the docstring. stderr is for human-readable diagnostics only.
- **Exit codes:** 0 = success, non-zero = failure. Document every non-zero code in the docstring.
- **Determinism:** no LLM calls, no network access unless declared, no reads/writes outside declared paths. If nondeterministic input is needed (timestamps, random seeds), take it as an argument.
- **Self-contained:** Dependencies are declared **inside the file** in a PEP 723 `# /// script` comment block. `uv` reads this block and installs deps automatically on `uv run` — no shared venv, no `requirements.txt`, no package layout. `uv run <file>` is the only invocation interface.
- **CLI-shell-out procedures are fine.** A procedure that is mostly a `subprocess.run` wrapper around `git`, `rg`, `gh`, `kubectl`, etc. is a valid procedure as long as it satisfies the contract above (declared inputs, documented outputs, pinned exit codes, no hidden nondeterminism). Procedures absorbed the old "CLI Tool" primitive — the point is the contract, not Python purity.

Reference: `skills/authoring-procedures/example/hello.py` is a minimal working example (~30 lines) showing a PEP 723 inline dep block, a third-party dep (`rich`), the contract docstring, and correct exit codes.

## 2. Test locally

Run with `uv run`:

```bash
uv run .claude/primitives/procedures/<name>.py <args>
```

On first run, `uv` resolves and installs pinned deps into an isolated venv — no manual setup needed.

Observables to check:
- **Happy path:** exits 0, stdout matches declared shape
- **Usage error:** missing or bad args → exits 2, usage message on stderr
- **Runtime error:** force a failure → exits non-zero, error on stderr, nothing on stdout

Document at least one self-test invocation in the procedure's docstring so the next person can reproduce the happy path without reading the source.

## 3. Verify

- **File exists** at `.claude/primitives/procedures/<name>.py`
- **`uv run` succeeds** on the happy path: `uv run .claude/primitives/procedures/<name>.py <happy-path-args>`
- **Exit 0 confirmed:** `echo $?` immediately after
- **Usage error returns 2:** `uv run .claude/primitives/procedures/<name>.py` (no args) → `echo $?` → `2`
- **Stdout shape matches docstring** — if JSON declared, parse it: `uv run ... | python -m json.tool`
- **No undeclared stderr on success:** `uv run ... 2>/dev/null` should produce the same stdout

For the reference example:
```bash
uv run skills/authoring-procedures/example/hello.py World
# → Hello, World!
echo $?   # → 0

uv run skills/authoring-procedures/example/hello.py
# → (stderr) Usage: hello.py <name>
echo $?   # → 2
```

## 4. Guide the user to test

Hand the user this script when you cannot run `uv` yourself:

> From the project root:
> ```bash
> uv run .claude/primitives/procedures/<name>.py <happy-path-args>
> echo "Exit: $?"
> ```
> 1. Paste the stdout. Does it match the declared output shape in the docstring?
> 2. Run without required args. Paste stderr and `echo $?`. Should be 2.
> 3. Paste the docstring's "Inputs / Outputs / Exit codes" block. Does it match what you observed?

You need all three reports before judging the procedure.

## 5. Tune on feedback

One change per iteration. Keep a 2-line `# changelog:` comment at the top of the procedure during active tuning.

### Failure taxonomy

| Symptom | Likely cause | Fix |
|---|---|---|
| `uv run` fails with dependency error | Dep not in the `# /// script` block inside the file, or version conflict | Add/pin the dep in the inline PEP 723 block — `uv` reads it automatically |
| Flaky output across runs | `time.time()`, `random`, undeclared env read | Thread nondeterminism through as a CLI argument |
| Exit code doesn't match docstring | Wrong `sys.exit()` call or unhandled exception exits 1 | Audit every exit path; handle exceptions explicitly |
| stdout polluted with library logs | Third-party lib writes to stdout | Redirect lib logging to stderr; test with `2>/dev/null` |
| Procedure grows beyond one file | Logic entangled with imports from a sibling module | Split into two procedures, or promote to a proper package outside the primitive layer |
| Declared stdin but reads from file | Mixed input channels confuse callers | Pick one: args OR stdin. Document it and stick to it |
| Network call not declared | Hidden HTTP in a transitive dep | Audit deps; declare any network access in the docstring or remove it |
| Editor/IDE flags unresolved import for a PEP 723 dep | Deps live only in `uv`'s ephemeral venv; the IDE can't see them | Ignore. This is expected — procedures are not meant to resolve in a project-wide interpreter. If it bothers you, point your IDE at `uv run <file> --python` output, but do not add the dep to a parent `pyproject.toml` |

### Red flags — stop and re-examine

- The procedure has an `import anthropic` or calls `subprocess` with `claude` → that is a subagent, not a procedure
- The docstring says "may" or "sometimes" regarding exit codes → pin every code
- You're adding a second `.py` file to support this procedure → split into two procedures or rethink the primitive boundary
- You're tuning without a failing invocation transcript in hand → capture one first

## Cross-references

- `planning-claude-code-plugins` — deciding whether the work belongs in a procedure vs. a skill, hook, or subagent
- `authoring-hooks` — if the procedure will be invoked from a hook script
- `authoring-subagents` — if the step needs the model to decide anything, it is a subagent, not a procedure
