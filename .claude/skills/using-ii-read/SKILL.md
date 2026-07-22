---
name: using-ii-read
description: Use when navigating a codebase that has been initialized with `ii init` and scanned with `ii scan`. Triggers on tasks like "what calls X", "what changes if I edit Y", "show me the outline of file Z", "read the body of symbol W", "who imports M", "find symbol N", or any structural / symbol-level question that would otherwise need Read/Grep across many files. Replaces native Read for in-project files (any file type) via `ii read`.
---

# Navigating with `ii` structure commands

## Overview

The flat `ii` verb surface is a read-only CLI over a SQLite graph of the codebase populated by `ii scan`. It answers structural questions in ~200 tokens that would cost ~2000 via native `Read`. Symbol-level outlines, body slices, transitive impact, and direct file content all available without grepping.

## Prerequisite

`.ii/graph.db` must exist and be current. If commands report `Graph is empty`, run:

```bash
ii scan
```

Scan is incremental — typically <100 ms when nothing changed. Flows are detected and traced by default; pass `--no-flows` to skip flow detection.

## Three core workflows

### 1. Trace call graph → identify relevant files

**"What breaks if I change X?"** — reverse direction (who depends on X):
```bash
ii impact <symbol|file|qn> --direction reverse --depth 3
```

**"What does X transitively use?"** — forward direction:
```bash
ii impact <symbol|file|qn> --direction forward --depth 3
```

**One-hop precision** — direct callers/callees only:
```bash
ii imports <file> --depth 1      # direct deps + imported_by
ii imports <file> --depth 3      # transitive both directions
```

Walks `CALLS` + `IMPORTS_FROM` edges. Output: `{seed, depth, direction, reached_count, reached: [{qn, file, external}]}`. Externals filtered by default; add `--include-external` to keep `external:<module>` sentinels.

Seed accepts: bare symbol name, project-relative file path, or full qualified name (starts with `sp:`).

### 2. Read file info → outline with signatures + docstrings

```bash
ii outline <file> --depth full
```

| Flag | Effect |
|---|---|
| `--depth top` | Top-level symbols only (no methods inside classes) |
| `--depth full` | All symbols including nested methods |
| `--kind class\|function\|method` | Filter to one kind |
| `--subproject <id>` | Disambiguate when same path lives in multiple subprojects |

Output: `{file, language, symbols: [{name, kind, line, end_line, signature, docstring, parent_qn}]}`. `signature` is fully reconstructed (params + annotations + return type). `docstring` is the leading docstring or JSDoc.

For multi-file orientation:
```bash
ii files --summary --path src/foo            # all files in src/foo + top-level symbol names
ii files --summary --no-private --no-tests   # cleaner project map
```

### 3. Get body of a particular symbol

```bash
ii read <file::Symbol>
```

The `file::Symbol` form reads the exact symbol span from the given file (e.g. `src/ii/cli.py::app`). The bare-file form reads the whole file.

Disambiguators:
- Pass full qn (`'sp:ii:src/.../store.py::GraphStore'`) for absolute precision

Output: `{qn, name, kind, file, line_start, line_end, signature, content_hash, drift_since_scan, body}`.

**Drift signal**: `drift_since_scan: true` means the file on disk differs from the last scan — line range may be wrong. Run `ii scan` to refresh.

**Non-symbol slices** (anonymous code blocks, plain text, line ranges, any file type):
```bash
ii read <file>                  # whole file
ii read <file> --lines 50-100   # line range
```

## Composite recipe — understand a feature end-to-end

```bash
# 1. Locate the entry symbol
ii find <name>

# 2. See its file's shape
ii outline <file> --depth full

# 3. Read just that symbol's source
ii read <file::Symbol>

# 4. See its callers (impact)
ii impact <name> --direction reverse --depth 2

# 5. See its deps (what it uses)
ii imports <file>
```

Five calls. Typical cost: ~600–1200 tokens. Native `Read` of the whole file would be ~2000–4000.

## Quick reference — all cmds

| Cmd | Purpose |
|---|---|
| `files [--glob --path --summary --no-tests --no-private --group-by dir\|subproject --subproject]` | List indexed files / project map |
| `outline <file> [--depth top\|full --kind --subproject]` | File skeleton |
| `find <name> [--kind --file --match exact\|substring\|fts --limit]` | Symbol → file:line. Supports nested `Class/method` + `/`-anchored top-level. `--match fts` = full-text search over names + signatures |
| `read <file> [--lines L1-L2 --no-limit]` / `read <file::Symbol>` | Any-file reader or symbol body (replaces native Read for in-project files) |
| `imports <file> [--include-external --depth --subproject]` | File deps + imported_by |
| `refs <name> [--calls --file --path --kind --limit --no-tests]` | References to a symbol. `--calls`: jedi-backed call-site resolution |
| `impact <name\|file\|qn> [--depth --direction reverse\|forward\|both --include-external]` | Transitive impact |
| `tree [--path --depth --files/--no-files --subproject]` | Directory tree |
| `stats [--top N]` | Counts, hubs, bridges |
| `tests <name> [--kind --file --depth --coverage]` | Tests that exercise the given symbol (TESTED_BY edges). `--coverage`: heuristic |
| `deadcode [--file --include-private --limit]` | Heuristic unused symbols |
| `map` | Top-level architecture landscape (pattern + layers + domains) |
| `view layer\|domain\|flow\|grid\|file <arg>` | Detailed architectural views |

All cmds accept `--json` for machine-parseable output. Default is YAML envelope `{ok, command, result}`.

## When NOT to use these cmds

- **Architectural planning** (layers, domains, flows, "where does this feature live") — use `ii map` / `ii view` (see `using-ii-map` skill). These cmds are symbol-level; `ii view`/`ii map` is layer/domain-level.
- **Editing** — use `ii edit` (see `using-ii-edit` skill) for symbol-level mutations with auto-import + lint. Use native `Edit`/`Write` for free-form edits and new files. These cmds are strictly read-only.
- **Grep over file contents** — use bash `rg` / `grep`. `ii find --match fts` covers names + signatures, not bodies.
- **Glob across all files** — use bash `find` / `ls`. `ii files` covers graph-indexed files only.
- **Files outside the project root** — `read` refuses these; use native `Read`.

## Gotchas

- After edits to source files, run `ii scan` (cheap; incremental) before re-querying. Cmds will warn via `drift_since_scan: true` when out of sync.
- TS / JS files: same surface works. `refs --calls` falls back to name-match (no LSP for TS yet).
- Symbol disambiguation: when multiple symbols share a name across files, `read` / `find` / `refs` either rank by file or require `--file` to disambiguate. Pass the full `sp:` qn for zero ambiguity.
- `impact` accepts a bare symbol name and resolves it to its containing file before BFS. Use the full qn for symbol-level (vs file-level) seed.
