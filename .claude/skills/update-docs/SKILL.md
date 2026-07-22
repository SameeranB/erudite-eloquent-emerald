---
name: update-docs
description: Use to write a session's outcomes back into the project's ii docs — fill the verify doc-health gaps and record what was built/changed/decided. Dispatches the docs-updater agent, which writes through the `ii docs` interface (not markdown).
---

# update-docs

Thin dispatcher. It hands the session off to the **`docs-updater`** agent, which maintains the project's docs through the structured `ii docs` interface (`ii verify` gap-list → `ii docs set`), never by editing markdown.

## What to do

Dispatch the `docs-updater` agent with this brief:

> The user ran update-docs. Read the preceding conversation — everything built, changed, decided, or deferred this session. Then maintain the project's docs through the `ii docs` interface per your system prompt: run `ii verify --json` for the doc-health work-list, and fill the flagged authored fields (current-state via `ii docs state set`; new backlog via `ii docs features add`/`set`; new debt via `ii docs debt add`/`set`; stale/incomplete codebase docs via `ii docs set <qn> <field>`). Authored fields only; never touch derived/system fields or `vision.md`. Report what you set and what you skipped.

## After it returns

Summarize to the user in ≤ 3 bullets:
- Which docs/fields changed and why (one line each).
- Anything the agent chose not to write, and why.

No diff dumps. No full file contents.
