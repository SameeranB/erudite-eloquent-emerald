---
name: using-ii-map
description: Use when planning, reviewing, or modifying a codebase initialized with `ii init`. Triggers on tasks like "what's the architecture", "what layers exist", "what domains does this codebase have", "what depends on what", "where do I add a new auth feature", "what flows go through this domain", "what's the data flow", "rename this layer", "merge two domains", or any architectural-context question that would otherwise need reading dozens of files. Provides hexagonal+DDD lens (layers × domains × submodules × flows) over the graph; pairs with `using-ii-read` for symbol-level reads.
---

# Navigating with `ii` architecture commands

## Overview

`ii view`, `ii map`, `ii scan`, `ii analyze`, and `ii declare` form the architectural lens over the codebase graph. They answer "where does this feature live, what layers does it cross, what flows pass through it, what's allowed to import what" in a few hundred tokens. Where the structure commands operate at the symbol level, these commands operate at the **layer × domain × submodule × flow** level.

Architecture state lives in the same `.ii/graph.db`. Layer/Domain/Submodule/FlowHead/Flow nodes + their edges are written by `ii analyze` (LLM) and `ii scan` (deterministic). User edits write at `USER_DECLARED` tier and survive re-analyze.

## Prerequisite

`.ii/graph.db` must exist + classification must have run. If commands say "No graph", run the build chain:

```bash
ii scan          # walk + parse + populate File/Symbol/IMPORTS_FROM/CALLS + detect + trace flows
ii analyze       # LLM tags layers/domains/submodules/outliers + descriptions
```

`ii scan` runs flow detection (heads + BFS trace) by default; pass `--no-flows` to skip. To trace a single flow from its head, use `ii trace <flow_head>`.

`ii analyze` caches on bundle-hash so re-runs are free unless the tree changed.

All write commands accept `--dry-run` to preview without committing.

## Three core workflows

### 1. Read the architecture (the agent's primary discovery loop)

```bash
ii map                                    # compact top: pattern + layers + domains (names + flow_count only)
ii view layer <literal>                   # one layer detail: files + domains_in_layer + submodules + flow_heads
ii view domain <name>                     # one domain: cells per layer + flows + imports_to/by + submodules
ii view flow <name_or_qn>                 # full call-graph trace with each step annotated layer+domain+depth
ii view grid                              # 2-D layer × domain matrix (file counts per cell)
ii view file <path>                       # per-file dig: layer + domains + symbols + import counts + is_flow_head
```

Output envelope: `{ok, command, result}`. Top-level `result.subprojects[i]` carries `pattern` (e.g. `hexagonal_ddd`, `layered`, `modular`), `confidence`, `rationale`, `layers[]`, `domains[]`, `edges_by_kind` (USER_DECLARED vs LLM_SUGGESTED counts).

Composite recipe — "plan a new feature in domain X":
```bash
ii map                                    # see all layers + which domains exist
ii view domain <closest_match>            # see the existing domain's cells + flows + neighbors
ii outline <one_cell_file>                # see the shape of the existing pattern
ii read <one_cell_file::ReferenceSymbol>  # study the implementation pattern
```
Four calls. Tells the agent exactly which (layer, domain) cells to populate for the new feature.

### 2. Inspect what tests cover what

Graph-derived from CALLS + IMPORTS_FROM where one side is a test file:

```bash
ii tests <symbol_or_file>             # tests that exercise this; reads TESTED_BY edges
ii tests <symbol_or_file> --coverage  # heuristic coverage assessment
```

Use this BEFORE editing a symbol. If `tests_count` is 0, you'll need to write tests; if non-zero, those tests will likely need updates.

### 3. Mutate the architecture (user-confirmed assignments, write USER_DECLARED tier)

Re-analyze will never overwrite these.

```bash
ii declare layer rename <old> <new>
ii declare layer set-canonical <literal> <interface|application|domain|infrastructure|...>
ii declare layer set-cross-cutting <literal> true|false
ii declare layer reorder <literal> <new_order>
ii declare layer describe <literal> <docstring>

ii declare domain rename <old> <new>
ii declare domain describe <name> <docstring>
ii declare domain assign <file_path> <domain_name>          # auto-creates domain if missing
ii declare domain unassign <file_path> <domain_name>
ii declare domain merge <src> <dst>                          # all src members → dst, src deleted
ii declare domain split <src> <new> --files <comma_list>
ii declare domain describe-entities <name> <entity...>
ii declare domain describe-rules <name> <rule...>
ii declare domain describe-interactions <name> <interaction...>

ii declare submodule assign <file_path> <submodule_path>
ii declare submodule unassign <file_path> <submodule_path>
ii declare submodule describe <path> <docstring>

ii declare outlier add <path> <reason>
ii declare outlier remove <path>
```

Project + subproject identity (name, purpose, languages, frameworks, test conventions, server config) lives under `ii constitution`:

```bash
ii constitution show [--subproject <id>]
ii constitution add <root> [--name --languages --id]
ii constitution remove <sp_id>
ii constitution set [<sp_id>] [--name --purpose --languages --frameworks]
ii constitution detect [--subproject <id>] [--dry-run]
```

Each `declare` command requires `--subproject <id>` if multiple subprojects exist; auto-resolves when only one.

## Quick reference — all arch cmds

| Cmd | Purpose | Writes? |
|---|---|---|
| `scan [--dry-run] [--no-flows]` | Walk + parse + populate File/Symbol/IMPORTS_FROM/CALLS + detect + trace flows. Idempotent + incremental. | yes (default) |
| `trace <flow_head> [--depth-cap N] [--dry-run]` | Trace ONE flow call-chain from its head via BFS through CALLS. | yes (default) |
| `analyze [--subproject] [--no-cache] [--dry-run]` | LLM tags layers/domains/submodules + descriptions. Cached on bundle-hash. | yes (default) |
| `verify` | Deterministic graph-integrity checker. | no |
| `map` | Top-level: pattern + layer + domain summaries. Compact by default. | no |
| `view layer <lit>` | One layer detail. | no |
| `view domain <name>` | One domain detail: cells, flows, imports_to/by, submodules. | no |
| `view flow <name>` | Full call-graph trace, layer+domain annotated per step. | no |
| `view grid` | 2-D layer × domain matrix (file counts per cell). | no |
| `view file <path>` | Per-file: layer, domains, submodules, symbols, is_flow_head. | no |
| `declare layer {rename,set-canonical,set-cross-cutting,reorder,describe}` | User edits to layers. | yes (USER_DECLARED) |
| `declare domain {rename,describe,assign,unassign,merge,split,describe-entities,describe-rules,describe-interactions}` | User edits to domains. | yes (USER_DECLARED) |
| `declare submodule {assign,unassign,describe}` | User edits to submodules. | yes (USER_DECLARED) |
| `declare outlier {add,remove}` | Mark/unmark paths as outside the architecture (entrypoints, migrations, etc.). | yes (USER_DECLARED) |
| `constitution {show,add,remove,set,detect}` | Manage project + subproject identity & conventions. | varies |
| `arch diff` | Graph diff between two scans. | no |

All cmds accept `--json` for machine-parseable output.

## The schema (what's actually in the graph)

Schema v3 added the eight non-code kinds below for UA-style breadth; foundations land empty in v3 — populated by later parsers.

| Node | What |
|---|---|
| `Subproject` | One per workspace member. Carries pattern + rationale + outliers in `extra`. |
| `Layer` | A horizontal slice. `extra.order` = top-to-bottom rank. `extra.cross_cutting` = util-like. `extra.docstring` = LLM-generated purpose. |
| `Domain` | A vertical business slice (auth, billing, ...). `extra.docstring` = LLM-generated purpose. |
| `Submodule` | Intermediate dir between layer root and leaves. |
| `FlowHead` | An entry-point Symbol. `extra.framework_kind` = fastapi_router / cli_typer / svelte_page / ... |
| `Flow` | A traced call chain from a FlowHead. `extra.truncated` = hit depth cap. |
| Plus existing: `File`, `Symbol`, `Dir` |
| `Config`    | A config file (yaml/toml/ini/.env). `extra.format`, `extra.keys`. |
| `Document`  | A docs file (markdown/rst). `extra.title`, `extra.heading_count`. |
| `Service`   | A deployable unit (compose/k8s/lambda). `extra.image`, `extra.ports[]`. |
| `Endpoint`  | An HTTP/RPC route. `extra.method`, `extra.path`, `extra.handler_qn`. |
| `Pipeline`  | CI workflow / DAG / ii pipeline. `extra.steps[]`, `extra.triggers[]`. |
| `Schema`    | Data schema (json-schema/openapi/proto/sql/pydantic). `extra.format`, `extra.root_types[]`. |
| `Table`     | SQL table. `extra.columns[]`, `extra.pk[]`, `extra.schema_qn`. |
| `Resource`  | Generic cloud resource (terraform/k8s). `extra.provider`, `extra.resource_type`. |

| Edge | What |
|---|---|
| `IN_LAYER`     | File → Layer |
| `IN_DOMAIN`    | File → Domain |
| `IN_SUBMODULE` | File → Submodule |
| `LAYER_ABOVE`  | Layer → Layer (ordering chain) |
| `HEAD_OF`      | FlowHead → Symbol (the entry symbol) |
| `FLOW_INCLUDES`| Flow → Symbol (ordered chain via `extra.order_idx` + `extra.depth`) |
| `TESTED_BY`    | production target → test symbol/file (graph-derived from CALLS+IMPORTS) |
| Plus existing: `CONTAINS`, `IMPORTS_FROM`, `CALLS`, `INHERITS`, `IMPLEMENTS`, `REFERENCES` |
| `ROUTES`        | Endpoint → Symbol (HTTP route implemented by handler; EXTRACTED) |
| `READS_FROM`    | Symbol → Table (function reads from DB table; LLM_SUGGESTED v1) |
| `WRITES_TO`     | Symbol → Table (function writes to DB table; LLM_SUGGESTED v1) |
| `MIDDLEWARE`    | Endpoint → Symbol (middleware function wraps endpoint; EXTRACTED) |
| `PUBLISHES`     | Symbol → Endpoint (publishes to event topic/queue; LLM_SUGGESTED v1) |
| `SUBSCRIBES`    | Symbol → Endpoint (consumer of event topic; LLM_SUGGESTED v1) |
| `CONFIGURES`    | Config → File\|Symbol (config file configures code unit; EXTRACTED) |
| `DOCUMENTS`     | Document → File\|Symbol\|Dir (doc describes code unit; LLM_SUGGESTED v1) |
| `DEPLOYS`       | Service → File\|Symbol (Dockerfile/k8s deploys entry; EXTRACTED) |
| `TRIGGERS`      | Pipeline → File\|Symbol\|Endpoint (CI/CD triggers script/test; EXTRACTED) |
| `MIGRATES`      | File → Table (migration file mutates table; EXTRACTED) |
| `DEFINES_SCHEMA`| Schema → Symbol (schema defines resolver/handler; EXTRACTED) |

New edge kinds shipped by ua-edgekind-expansion are registered in the enum but only emitted once their detectors land (see ua-noncode-parsers, ua-classifier-subagent).

Every edge carries `confidence_tier`: `EXTRACTED` (deterministic scan), `RESOLVED` (LSP/jedi), `INFERRED` (heuristic), `LLM_SUGGESTED` (classify output), `USER_DECLARED` (mutations). Re-scans never overwrite `USER_DECLARED`.

## Composite recipe — plan + implement a feature

```bash
# 1. What's the architecture?
ii map

# 2. Closest existing domain?
ii view domain auth

# 3. Each layer's existing cell file — see the pattern:
ii outline interface/http/routers/auth.py
ii outline usecase/auth.py
ii outline service/auth.py
ii outline core/entity/auth.py

# 4. One flow, end-to-end, annotated:
ii view flow login_with_google_token

# 5. Existing tests for the production symbol you'll modify:
ii tests login_with_google_token

# 6. Plan: add Google OAuth as new files mirroring the auth cells.
#    (Implement via ii edit / ii create — see using-ii-edit skill.)
```

~8 calls, ~2k tokens. Native Read of all 5 files = ~10k+.

## When NOT to use these cmds

- **Symbol-level reads** — use `ii read` / `ii outline` / `ii find` (see `using-ii-read`). These commands are layer/domain-level; the structure commands are symbol-level.
- **Editing code** — use `ii edit` / `ii create` / `ii rm` (see `using-ii-edit`). `ii declare` mutations only re-tag the architecture, not the code.
- **First-time codebase setup** — run `ii scan` then `ii analyze` once; you don't need this skill for that.
- **Codebases that don't fit hex/DDD** — analyze still works (LLM picks `ad_hoc` or `modular`) but the layer/domain ontology may be loose. Trust the `confidence` field.

## Gotchas

- **Re-analyze after big restructuring** — when many files move, analyze cache invalidates and the LLM re-runs. Pass `--no-cache` to force.
- **Flows can be sparse on async codebases** — Python `await receiver.method()` calls may resolve only to the receiver's file (not the specific Symbol). View one flow with `ii view flow` — if `steps` count is 1, the resolver couldn't symbolically chain it. The flow_head + file annotation still tells the agent which file owns the next layer.
- **`USER_DECLARED` edges survive re-scan; LLM ones don't.** Use mutations (`ii declare domain assign`, etc.) to lock in disagreements with the LLM rather than re-running analyze and hoping.
- **Outliers** — files marked as outliers (`ii declare outlier add main.py "entrypoint"`) skip the layer/domain ontology. Use for migrations, scripts, entry files, test fixtures.

## Workflow pairing

| Task | Skill |
|---|---|
| "Where does this feature live?" / "What layers exist?" / "What domain is X?" | **this skill** (`ii map` / `ii view`) |
| "What does this function call?" / "Where is X defined?" / "Read this symbol's body" | `using-ii-read` |
| "Replace this function body" / "Add this method" / "Create this file" | `using-ii-edit` |

Three skills cover the read-plan-write loop with the graph as the single source of truth.
