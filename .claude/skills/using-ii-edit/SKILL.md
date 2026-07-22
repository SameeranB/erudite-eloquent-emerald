---
name: using-ii-edit
description: Use when modifying or authoring source code in a codebase initialized with `ii init` — replacing a function/method/class body, adding a new top-level symbol, deleting a symbol, or creating a brand-new file. Triggers on phrases like "edit X", "rewrite Y", "modify the body of Z", "replace this function", "add a method to class W", "remove symbol N", "create a new file at PATH", or any code-mutation task at symbol or file granularity. Replaces native Edit AND native Write for in-project source files. Every successful write auto-runs import resolution, the linter, and an incremental graph rescan so the new content is queryable via `ii structure` immediately. Do NOT use for free-form edits not anchored to a symbol within an existing file (fall back to native Edit) — but DO use for new files (use `ii edit create`, not Write).
---

# Mutating code with `ii edit`

## Overview

`ii edit` is the stateless write surface. Each cmd is one-shot + atomic. Every successful write runs the same pipeline automatically:

```
pre-flight (graph lookup + drift check)
  → indent (auto-adjusted to splice site)
  → atomic write (tmp + os.replace)
  → auto-import (project graph + jedi)
  → lint (ruff for Py, eslint→tsc for TS)
  → incremental rescan of the affected file
```

**Agent does not touch imports, indentation, or the linter.** Output reports what the pipeline did so you can decide whether to keep the result.

## Prerequisites

- `.ii/graph.db` must exist + be current. Run `ii init` once, `ii arch scan` after any out-of-band edits.
- Cmds refuse with `error` envelope when the symbol is missing from the graph or the file has drifted since the last scan.

## Five cmds

### `ii edit symbol <qn>` — replace a symbol's source

```bash
ii edit symbol <qn|name> --content "<new body>"
```

`<qn>` accepts:
- Full qualified name (`sp:ii:src/ii/cli.py::app`) — zero ambiguity
- Bare name (`run_scan`) — only when globally unique
- Nested path (`GraphStore/upsert_edge`) — class/method form

Content is read from `--content` or, when `--content` is omitted, from stdin. Indentation auto-adjusts to the symbol's existing indent base — you provide the body at any indent level (typically zero).

**Multi-line content — three working forms** (use single quotes to avoid shell expansion of `$`, `\`, etc.):

```bash
# 1. Inline single-quoted string (simple bodies)
ii edit symbol foo --content 'def foo():\n    return 42'

# 2. Heredoc piped via stdin (recommended for multi-line)
ii edit symbol foo <<'EOF'
def foo() -> int:
    return 42
EOF

# 3. From a temp file
cat <<'EOF' > /tmp/foo.py
def foo() -> int:
    return 42
EOF
ii edit symbol foo --content "$(cat /tmp/foo.py)"   # ← double-quoted command-substitution, only works for trusted content
```

**Avoid**: passing `$(cat ...)` directly without a temp file, and avoid backticks. Heredoc (`<<'EOF'`) into stdin is the safest pattern.

### `ii edit insert <file>` — add a new symbol

```bash
ii edit insert <file> (--after <qn> | --before <qn> | --at-line N) --content "<new block>"
```

Exactly one positioning flag. Inserted block's indent inherits from the anchor's indent base. New symbol's imports auto-added the same way.

### `ii edit delete <qn>` — remove a symbol

```bash
ii edit delete <qn>
```

Removes the symbol's span. No body required. Lint runs after to surface any references that now dangle.

### `ii edit create <file>` — create a brand-new file

```bash
ii edit create <project-relative path> --content "<full file contents>"
ii edit create <path> <<'EOF'
<contents from stdin>
EOF
```

Use this **instead of native `Write`** for any file inside the project root. The pipeline runs auto-import + lint on the new file, then incrementally rescans so the new symbols are immediately queryable via `ii structure body / outline / locate`.

Refuses if the file already exists; pass `--force` to overwrite. To modify an existing file's contents at symbol granularity, use `edit symbol` instead — `create` is only for fresh files.

### `ii edit delete-file <path>` — remove a whole file

```bash
ii edit delete-file <project-relative path>
```

Use this **instead of `rm`** for any file inside the project root. Atomic delete + incremental rescan purges the file's full subgraph (File node + Symbol nodes + non-USER_DECLARED outbound edges). USER_DECLARED edges are not preserved here — when the underlying file is gone, its annotations are stale by definition.

No lint or auto-import (no content remains to analyze). Reverse via `git checkout -- <file>` while the file is still tracked.

## Flags (every cmd)

| Flag | Effect |
|---|---|
| `--dry-run` | Run the full pipeline (indent + auto-import simulation + would-be diff). No disk write. `result.written: false`. |
| `--strict` | Refuse the write if `lint.errors_remaining` is non-empty after auto-fix. File restored to pre-edit state atomically. |
| `--force` | Bypass drift check when graph is older than the file. |
| `--json` | Emit JSON envelope. Default is YAML. |

## Output envelope (same shape every cmd)

```yaml
ok: true
command: edit.symbol
result:
  written: true                    # false on dry-run or pre-flight refusal
  file: src/fix/auth.py
  symbol: User/login
  new_line_range: [50, 57]         # post-edit lines occupied by the symbol
  diff: |
    @@ -50,5 +50,8 @@
    ...
  auto_imports:
    added:
      - { line: 3, statement: "from typing import Optional" }
    skipped_ambiguous:
      - { name: "Helper", candidates: ["sp:..::Helper", "..."] }
  lint:
    tool: ruff
    ran: true
    errors_before: 2
    auto_fixed: ["F401: unused import 'os'"]
    errors_remaining: []
  file_hash_before: "..."
  file_hash_after:  "..."
```

## Recommended workflow

```bash
# 1. Pull context for the edit
ii structure body <qn>                    # current source + drift flag
ii structure outline <file> --depth full  # see surroundings
ii structure imports <file>               # see what's already imported

# 2. Preview the edit
ii edit symbol <qn> --content "$NEW" --dry-run

# 3. Commit
ii edit symbol <qn> --content "$NEW"

# 4. If unhappy:
git checkout -- <file>
```

## Auto-import behavior

- After every write, the file's AST is walked for unresolved names.
- Each unresolved name is looked up in the project graph (Python) plus jedi if available.
- **Single candidate** → `from <module> import <name>` added at the top of the import block, alphabetized within existing imports. Reported in `auto_imports.added`.
- **Multiple candidates** → SKIPPED. Reported in `auto_imports.skipped_ambiguous` with the candidate qns. **You must resolve manually** (re-edit with the explicit import inline, or pass the right module path in your content).
- **Builtins** → ignored.
- **Already-imported names** → no duplicate added.
- **TS / JS** → currently no auto-import (Python graph only); use explicit imports in your content.

## Lint behavior

- **Python**: detects `ruff` on PATH. Runs `ruff check --fix` to apply auto-fixes (unused imports, import order, etc.). Then reports `errors_remaining` from a second `ruff check` pass.
- **TS / JS**: detects `eslint` + project config; falls back to `tsc --noEmit` if eslint missing/unconfigured; falls back to no-op if neither available.
- Lint is **non-blocking by default**: the write commits even when `errors_remaining` is non-empty. Pass `--strict` to make the write transactional with lint.
- Missing linter → `lint.ran: false` + `reason` in the envelope; write still commits.

## Drift handling

If the file's current SHA-256 differs from the hash the graph recorded at the last `arch scan`, the cmd refuses with `error: "File has drifted..."` and `ok: false`.

Fix paths:
- `ii arch scan` (incremental; usually <100ms) — re-aligns the graph, then re-run the edit.
- `--force` — bypass the check. Line ranges may be wrong if the file structurally changed; double-check the diff.

## Rule of thumb — which cmd

| Goal | Cmd |
|---|---|
| Create a brand-new in-project source file | `ii edit create <path> --content ...` |
| Replace a symbol's body | `ii edit symbol <qn> --content ...` |
| Add a top-level symbol next to an existing one | `ii edit insert <file> --after <qn> --content ...` |
| Delete a symbol | `ii edit delete <qn>` |
| Delete a whole file | `ii edit delete-file <path>` |
| Free-form edit inside an existing symbol body | `ii edit symbol <containing-qn>` with the full new body |
| Edit a markdown / yaml / json / config file | native `Edit` |
| Edit a file outside the project root | native `Edit` |

## When NOT to use `ii edit`

- **Free-form edits not anchored to a symbol** (e.g. tweak a comment block at module scope, fix a single line in a config) → use native `Edit`. `ii edit` requires either a symbol qn or a specific anchor.
- **Files outside the project root** → use native `Edit`. ii refuses to touch them.
- **Multi-file refactors as a single atomic unit** → run cmds in sequence. There is no batch mode. If you need transactional multi-file, use `git stash` + sequence + verify + `git commit` or `git stash drop` on failure.
- **Editing a non-source file** (markdown, yaml, json, config) → use native `Edit`. `ii edit symbol/insert/delete` operate on graph-indexed Python/TS symbols. (`ii edit create` works for any extension, but only for new files.)
- **Editing a just-created file in the same session** → still use `ii edit symbol`. The `create` cmd auto-rescans, so the new file's symbols are queryable immediately.

## Revert

`ii edit` does not implement undo. Use git:

```bash
git diff <file>              # inspect what changed
git checkout -- <file>       # discard all changes to that file
git restore --staged <file>  # if you already staged
```

## Gotchas

- **Auto-import to wrong module**: if your project has duplicate symbol names that resolve cleanly to one, the tool may pick the wrong one. Inspect `auto_imports.added` in the envelope before relying on the write.
- **Indent inheritance assumes the splice site's indent is canonical**: if your file mixes tabs + spaces, results are unpredictable. Run `ruff format` first to normalize.
- **Linter passes don't reformat the whole file**: ruff's `--fix` only addresses lints, not formatting drift. Pair with `ruff format` separately if you care about style.
- **Bare-name resolution**: `ii edit symbol User` works when `User` is globally unique. When ambiguous, pass the full qn (`sp:fix:src/fix/auth.py::User`). Use `ii structure locate User` first to enumerate candidates.
- **No partial undo**: there's no per-edit history. Either keep it (and ship), or `git checkout` (and start over).
- **Method qn**: nested-path form is `ClassName/method`. Full qn is `sp:<id>:<file>::ClassName/method`. Both work.

## Quick reference

| Cmd | Required | Optional |
|---|---|---|
| `edit create <file>` | `--content` or stdin | `--force --dry-run --json` |
| `edit symbol <qn>` | `--content` or stdin | `--dry-run --strict --force --json` |
| `edit insert <file>` | `--after`/`--before`/`--at-line` + `--content` or stdin | `--dry-run --strict --force --json` |
| `edit delete <qn>` | — | `--dry-run --force --json` |
| `edit delete-file <file>` | — | `--dry-run --json` |

`ii edit` (no subcommand) → namespace doc envelope.

## TS auto-import (now supported)

For `.ts` / `.tsx` / `.js` / `.jsx` edits, the auto-import resolver looks up unresolved TS identifiers in the project graph and emits `import { Name } from './relative/path';` at the top of the file. Same as Python in spirit. Notes:

- **Relative paths only** in v1 — the resolver does not honor `tsconfig.json` `paths` aliases in the reverse direction. You may see `./../lib/foo` where your project convention is `$lib/foo`; the linter or a follow-up edit can normalize.
- **Named imports only** — no default imports auto-inferred. If you need `import X from './m'`, write it explicitly in your content.
- **JSX intrinsics** (lowercase elements like `<div>`, `<span>`) are NOT auto-imported.
- **TS globals** (`console`, `JSON`, `Promise`, `Math`, etc.) are NOT auto-imported.
