# Telemetry Test-Setup Proposal (research + design)

**Status:** PROPOSAL ONLY. No tests are implemented by this document. This is the
design the team can approve before any test code is written.

**Scope.** Automate testing of the telemetry pipeline across three tiers:

| Tier | What | Where it runs | Deliverable here |
|---|---|---|---|
| 1 | Host-side automated tests: JSONL **log validator** + **analyzer unit tests** | Mac/CI, **no emulator** | full design + tooling decision |
| 2 | Mod **telemetry self-test** (C++ `#if DEBUG_BUILD`) — scripted deterministic battle | Emulator/device, semi-manual | architecture only (follow-up build) |
| 3 | Full headless E2E | Emulator | rationale for OUT OF SCOPE |

---

## 0. Research (ctx7) — what this design relies on

Per the project ctx7 rule, library APIs were verified against current docs rather than memory.

**pytest** — resolved `/websites/pytest_en_stable` (also `/pytest-dev/pytest` v9.0.0; picked the
stable-docs mirror for higher snippet coverage). Facts relied on:
- **Run invocation:** `python -m pytest [...]` — "adds the current directory to `sys.path`", which lets
  the tests import `analyze.py` without packaging/installing it. This is the recommended invocation
  for a not-installed source tree (matters because the analyzer is a loose stdlib script, not a package).
- **`tmp_path` fixture:** per-test `pathlib.Path` to a unique temp dir, auto-created before and
  auto-cleaned after the test. Used for tests that need to write a synthetic log file to disk and feed
  it through the validator/analyzer CLI path.
- **`conftest.py`:** auto-discovered fixture/config file; fixtures defined there are visible to all
  tests in its directory subtree without import. We use it to expose the `socket.log` path and a
  `run_analyzer` helper as shared fixtures.
- **`pytester` fixture** (from the docs' plugin-test example): confirms pytest can drive
  `makepyfile` / `runpytest` / `assert_outcomes` — not needed for our suite, but confirms the
  `result.assert_outcomes(passed=N)` self-test pattern if we ever wrap the validator as a plugin.
- **parametrize:** the canonical way to run one test body over many cases (every captured log file,
  every synthetic fixture) is `@pytest.mark.parametrize` (used for the "validate every `.log` in
  `fixtures/logs/`" sweep).

**jsonschema** (Python lib) — resolved `/python-jsonschema/jsonschema` (v4.25.1). Facts relied on:
- **Validator classes are draft-pinned:** `Draft202012Validator`, `Draft7Validator`, etc., each
  implementing the `Validator` protocol. **Recommendation: pin `Draft202012Validator`** (newest stable
  draft, explicit, no "auto-detect from `$schema`" surprises).
- **Collect ALL errors, don't fail-fast:** `v = Draft202012Validator(schema)` then
  `sorted(v.iter_errors(instance), key=lambda e: e.path)`. `iter_errors` yields every violation in a
  record — exactly what a log validator wants (report all bad fields in one line, not just the first).
- **`is_valid(instance)`** for a cheap boolean check; **`validate(instance, schema)`** raises
  `ValidationError` on the first error (use for "assert this one synthetic line is good").
- **`format` is opt-in:** format keywords (e.g. `ipv4`) are NOT checked unless you pass a
  `format_checker` (`Draft202012Validator.FORMAT_CHECKER`). Our schemas avoid `format` and use
  `enum`/`minimum`/`maximum`/`pattern` instead, so this is a non-issue — noted so nobody assumes
  `format` validates for free.

**JSON-Schema authoring note (from validator docs):** plain JSON Schema (any draft) does **not** reject
duplicate object keys — the spec assumes keys are already unique, and by the time JSON is parsed into a
Python dict the duplicates are gone (last-wins). Therefore the **dup-key check cannot be a schema rule**;
it must be a parse-layer check (see Tier 1). Schema handles required/types/enum/range; the parse layer
handles dup-keys. This split is the core of the validator design.

> ctx7 quota: all four commands (2 `library`, 2 `docs`) succeeded; no quota fallback needed.

---

## 1. Directory structure + architecture

All new test assets live under `tools/telemetry_analyzer/` (next to the code under test) so the host
tool is self-contained and the analyzer stays importable via `sys.path` (the `python -m pytest` fact).
Captured real logs stay where they already are (`build/Luminescent_ExLaunch/socket.log`, gitignored);
a **copied, committed** snapshot lives under `fixtures/logs/` so CI has a stable real-data fixture that
doesn't depend on the gitignored build tree.

```
tools/telemetry_analyzer/
├── analyze.py                      # (exists, UNCHANGED) code under test
├── README.md                       # (exists, UNCHANGED)
├── validate_log.py                 # NEW Tier-1: log validator (CLI + importable)
├── schemas/                        # NEW: one JSON Schema per event type (Draft 2020-12)
│   ├── _envelope.json              #   shared envelope: ev/seq/t (+ $defs: side, slot, monref)
│   ├── start.json
│   ├── dmg.json
│   ├── hpset.json
│   ├── turn.json                   #   active map = {"P":{<pos>:<slot>},...}; pos/slot ranges
│   ├── switch.json
│   ├── move.json                   #   prio: integer, minimum:-7, maximum:5  (catches garbage)
│   ├── faint.json
│   ├── weather.json
│   └── terrain.json
├── pyproject.toml                  # NEW: dev deps (pytest, jsonschema) + pytest config
└── tests/
    ├── conftest.py                 # NEW: shared fixtures (paths, run_analyzer, load_schema)
    ├── fixtures/
    │   ├── logs/
    │   │   ├── socket_real.log     # committed snapshot of the captured socket.log (real fixture)
    │   │   ├── clean_doubles.jsonl # synthetic: well-formed doubles battle (golden)
    │   │   ├── dupkey_turn.jsonl   # synthetic: TURN with {"5":2,"5":3,"5":4} (must be flagged)
    │   │   ├── garbage_prio.jsonl  # synthetic: MOVE prio=71770184 (must be flagged)
    │   │   └── missing_fields.jsonl# synthetic: DMG missing `eff`/`dmg` (must be flagged)
    │   └── expected/
    │       └── clean_doubles.aggregates.json  # golden analyzer --json output for the clean fixture
    ├── test_validate_log.py        # validator unit + integration tests
    └── test_analyzer.py            # analyzer aggregate tests over fixtures
```

**Wiring / how it runs:**
- Tests import the analyzer with `import analyze` and the validator with `import validate_log`. Because
  `tests/` and the two modules share the `tools/telemetry_analyzer/` dir, `python -m pytest` (run with
  that dir on `sys.path`) resolves both. `conftest.py` does a one-line `sys.path` insert of its parent
  so the suite runs from the repo root too.
- `pyproject.toml` carries `[tool.pytest.ini_options] testpaths = ["tests"]` and the dev-dependency
  group, so `python -m pytest` from `tools/telemetry_analyzer/` "just works".

---

## 2. Tier 1 — host-side automated tests (the priority)

### 2a. Log validator (`validate_log.py`)

**Job:** given any captured log, confirm every telemetry line is a well-formed event of its type, and
flag the two known mod-side bug classes plus generic schema violations. Two layers, because (per the
ctx7 authoring note) JSON Schema alone cannot see duplicate keys:

**Layer A — parse layer (reuses the analyzer's proven logic).** `analyze.py` already ships a strict
parser: `_no_dup_pairs_hook` + `DuplicateKeyError`, surfaced through `iter_events(lines, drops=...)`.
The validator should **import and reuse `analyze.iter_events`** rather than re-implement parsing. The
`drops` list it returns is exactly the **duplicate-JSON-key flag** (the documented TURN `active`-map
benched-mon bug). Confirmed against the real fixture — a live TURN line is:

```
{"ev":"TURN",...,"active":{"P":{"0":0,"2":1,"5":2,"5":3,"5":4},"O":{"1":0,"3":1}}, ...}
```

`"5":2,"5":3,"5":4` → three duplicate `"5"` keys → caught by the parse hook, lands in `drops` with its
salvaged turn number. The validator reports each as
`DUP_KEY  line=N  ev=TURN  t=1  (benched-mon active-map bug)`.

**Layer B — schema layer (jsonschema).** Each parsed event dict is routed by its `ev` field to the
matching schema in `schemas/` and validated with a pinned `Draft202012Validator`, collecting **all**
errors via `iter_errors`:

```python
from jsonschema import Draft202012Validator
validator_for = {ev: Draft202012Validator(load_schema(ev)) for ev in EVENT_TYPES}
# ...
errs = sorted(validator_for[ev].iter_errors(event), key=lambda e: list(e.path))
for e in errs:
    report(line_no, ev, e.json_path, e.message)   # required-field / type / enum / range
```

What the schemas enforce (from `telemetry-event-log.md`):
- **required fields + types** — envelope `ev`(string)/`seq`(int)/`t`(int|null); per-event `atk`/`def`/
  `move`/`eff`/`dmg`/`ko` for DMG; `rule`/`teams` for START; `active`/`weather`/`terrain` for TURN; etc.
- **enums** — `ev` ∈ the 9 known types; `rule` ∈ {SINGLE,DOUBLE,...}; `side` ∈ {P,O}; `cat` ∈
  {PHYS,SPEC,STATUS}; SWITCH `cause` ∈ {LEAD,MANUAL_OR_PIVOT,manual,pivot,forced,faintReplace,UNK}.
- **ranges** — `slot` 0–5; `pos` 0–3 (or the junk sentinel); `eff` `minimum:0`; **`prio` integer
  `minimum:-7, maximum:5`**. The real log carries `"prio":71770184` (and 71770121, 71835720, …) — all
  vastly outside −7..5, so the MOVE schema flags every one as
  `MOVE.prio = 71770184 is greater than the maximum of 5` (the **garbage-prio** class).

> **Why a schema range catches `prio` but the analyzer ignores it:** the analyzer deliberately drops
> `prio` (documented garbage) and still produces correct aggregates. The validator's job is the
> opposite — it must *notice* the garbage and fail, so the mod team gets a red signal until the offset
> is fixed. Same data, two complementary tools.

**Missing-fields class:** handled entirely by schema `required`. A DMG line missing `eff`/`dmg` yields
`'eff' is a required property` per missing field.

**CLI mode** (run on any captured log, no pytest):
```bash
python3 tools/telemetry_analyzer/validate_log.py build/Luminescent_ExLaunch/socket.log
python3 tools/telemetry_analyzer/validate_log.py path/to/log --strict   # exit 1 if ANY issue
cat socket.log | python3 tools/telemetry_analyzer/validate_log.py -
python3 tools/telemetry_analyzer/validate_log.py log --json             # machine-readable report
```
Output = a per-line issue list grouped by class (`DUP_KEY`, `SCHEMA`, `UNKNOWN_EV`) + a summary
(`N lines, M events, K dup-key, J schema violations`). Exit non-zero under `--strict` so it can gate CI
and the Tier-2 self-test. By default (non-strict) it reports and exits 0, mirroring the analyzer's
"degrade gracefully" stance, since today's real captures legitimately contain the known bugs.

**pytest integration** (`test_validate_log.py`):
- `test_dupkey_turn_flagged` — feed `dupkey_turn.jsonl`, assert ≥1 `DUP_KEY` issue with `ev=TURN`.
- `test_garbage_prio_flagged` — feed `garbage_prio.jsonl`, assert a `SCHEMA` issue on `MOVE.prio` max.
- `test_missing_fields_flagged` — feed `missing_fields.jsonl`, assert `required` errors for `eff`,`dmg`.
- `test_clean_doubles_passes` — `clean_doubles.jsonl` yields **zero** issues.
- `test_real_socket_log_known_classes` — over the committed `socket_real.log`, assert the validator
  finds the *expected* dup-key + garbage-prio issues and **no surprises** (locks current known-bug set;
  this test flips to "clean" once the mod fixes the active-map + prio offset — a useful regression gate).
- Parametrized sweep: `@pytest.mark.parametrize` over every `fixtures/logs/*.jsonl` asserting the
  validator never crashes (robustness) and each synthetic file's expected issue-class is present.

### 2b. Analyzer unit tests (`test_analyzer.py`)

Exercise the pure aggregation functions and the end-to-end `--json` path over fixtures.

**Fixture strategy (two sources, deliberately):**
1. **Real `socket_real.log`** (committed snapshot) — proves the analyzer survives true messy capture
   (logger banners, `[ip]` prefix, dup-key TURN drops, projected HP). Assertions are *structural /
   count-level* (it parses N battles, drops K dup-key lines, `event_counts` match the `grep` census:
   2 START, 38 DMG, 25 MOVE, 10 SWITCH, 8 TURN, 2 FAINT), not brittle exact numbers, because real
   capture is rough.
2. **Synthetic golden `clean_doubles.jsonl`** — hand-authored well-formed doubles battle (clean TURN
   `active` maps with no pos=5 dup keys, real WEATHER/TERRAIN set-events). This is where we assert the
   *interesting* aggregates the real log can't yet exercise (because its TURN lines all drop):
   - **coverage** — `offensive.atk_types_carried/used/landed_super`, `carried_but_not_used`,
     `answer_check_per_opponent` (the type-chart SE logic), `defensive.super_effective_hits_on_player`.
   - **positioning** — `switch_count`, `leads`, `ko_sequence` attribution, **`field_time_per_mon`** and
     **`matchup_over_time`** (these are the BLOCKED-on-real-capture metrics; synthetic clean TURN lines
     unblock them — directly testing the analyzer's documented "verified against synthetic clean data").
   - **environment** — `weather_set_events`, `weather_active_turns`, `presence_by_side`.
   - Golden compare: assert `analyze.main([...,"--json"])` output equals
     `expected/clean_doubles.aggregates.json` (regenerated intentionally when behavior changes).
3. **Targeted unit fixtures** — tiny inline JSONL strings inside the test for pure helpers:
   `classify_eff` (super/neutral/resisted/immune/immune-at-0), `dedupe_types(["Fire","Fire"])`,
   `_eff_multiplier` / `_super_effective_attacker_types` against the built-in chart,
   `segment_battles` (START resets battle; leading partial battle warns), and `iter_events` dup-key drop.

`conftest.py` fixtures: `socket_log_path`, `fixtures_dir`, `load_fixture(name)`, and `run_analyzer(args)`
(invokes `analyze.main(argv)` capturing stdout / parsing `--json`). `tmp_path` is used where a test must
write a synthetic log to disk and run the CLI file-path branch.

### 2c. Tooling recommendation (headline)

**Adopt `pytest` + `jsonschema` as dev-only dependencies; keep `analyze.py` itself stdlib-only.**

| Option | Pros | Cons |
|---|---|---|
| **pytest + jsonschema (recommended)** | `iter_errors` gives all-errors-per-line for free; declarative per-event schemas are the right artifact for a *data-contract* test and double as living schema docs; `parametrize`/fixtures/`tmp_path` make the fixture sweep and golden-compare terse; pytest is the de-facto standard. | Two dev deps + a `pyproject.toml`; contributors must `pip install` to run tests. |
| stdlib `unittest` + hand-rolled validation | zero deps, matches the analyzer's current ethos; runs anywhere with bare `python3`. | Re-implementing required/type/enum/range checks by hand is error-prone and verbose; no clean "collect all errors"; schemas-as-code are worse documentation than schemas-as-JSON; every new event type = more bespoke validator code. |

Rationale: the analyzer is a runtime artifact that may ship near the device path, so its **zero-dep
constraint is worth preserving** — tests do **not** import test deps into `analyze.py`. But the *test
tooling* is host/CI-only and never deploys, so the dependency cost is contained. The validator's whole
value is being a faithful, low-effort encoding of the **data contract** in `telemetry-event-log.md`;
JSON Schema is purpose-built for that and `jsonschema.iter_errors` is exactly the API needed.
`validate_log.py` should **import the dependency lazily** and print a clear "pip install jsonschema"
message if missing, so its CLI degrades instead of crashing on a bare interpreter.

### 2d. Install / run

`pyproject.toml` (new, under `tools/telemetry_analyzer/`):
```toml
[project]
name = "telemetry-analyzer-tests"
version = "0"
[project.optional-dependencies]
dev = ["pytest>=8", "jsonschema>=4.25"]
[tool.pytest.ini_options]
testpaths = ["tests"]
```
Commands:
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e 'tools/telemetry_analyzer[dev]'   # or: pip install pytest jsonschema
python -m pytest tools/telemetry_analyzer        # run the suite (note: python -m, for sys.path)
python3 tools/telemetry_analyzer/validate_log.py build/Luminescent_ExLaunch/socket.log
```

---

## 3. Tier 2 — mod "telemetry self-test" (C++) — ARCHITECTURE ONLY

> Design only. This is a **follow-up build**, NOT a deliverable of this proposal. It exists to shrink
> the manual loop (today: rebuild → redeploy → relaunch → walk to a battle → fight), giving a
> **deterministic** telemetry stream the Tier-1 validator can gate on.

**Concept:** a `#if DEBUG_BUILD` self-test that, on a trigger, builds a fixed party and auto-starts a
scripted doubles battle, reusing the already-working **Battle Tool** primitives. The mod already
satisfies `DEBUG_BUILD=1` for all make targets (per `dev-tooling.md`), so no build-config change.

**Trigger options (pick one):**
- A new **ImGui "Run Telemetry Self-Test" button** in the existing Battle Tool (`ui/tools/battle_tool.h`)
  — lowest effort, builds on the proven ZL+ZR overlay + Battle Tool (`Give Player Party` +
  `Start Doubles Battle` already work in-game).
- Or a **boot flag** via the JSON feature-activation system (`features/activated_features.h`) so the
  battle auto-launches on load for hands-off capture.

**What it scripts (deterministic):**
1. Build a **fixed player party** — 4 preset Lv50 mons with known species/types/**4 known moves each**,
   reusing `InitialSpec`→`PokemonParam`→`AddMember`/`CoreParam::SetWaza` (the Battle Tool's
   `Give Player Party` path). Fixed so the START snapshot and coverage aggregates are predictable.
   Include at least one **weather/terrain move** (e.g. Rain Dance) so the currently-unverified
   WEATHER/TERRAIN hooks finally fire and get validated.
2. Start a **wild doubles battle** with a **fixed enemy party** —
   `CreateSimpleParty`→`SetupBattleWild`→`param->fields.rule = BTL_RULE_DOUBLE`→`EncountStart`
   (the `SpWildBtlSetExtra` recipe). Enemy species chosen to make the `answer_check` meaningful
   (e.g. include a Steel/Ground type to exercise "no answer to Steel"). **Must populate the player
   party first** — battle setup crashes on an empty party (known gotcha).
3. Optionally drive the **first turn** deterministically if a scripted-input path is reachable; if not,
   a human plays a short, written **3-move script** (see manual residue) — still far cheaper than
   reaching a wild battle by walking.

**Output → capture → validator hookup:** the scripted battle emits the normal JSONL telemetry stream
over the existing rombase logger. The host already runs `scripts/logger_server.py 3080`, writing
`socket.log`. The self-test loop becomes:
```
(in-game) trigger self-test → scripted doubles battle → JSONL over logger
   → socket.log on host
   → python3 tools/telemetry_analyzer/validate_log.py socket.log --strict   # Tier-1 gate
   → python3 tools/telemetry_analyzer/analyze.py socket.log                 # eyeball aggregates
```
Because the party/enemy/moves are fixed, the validator's `--strict` exit code becomes a meaningful
**pass/fail for a mod change**: e.g. after the active-map fix, the dup-key class should vanish; after
the prio-offset fix, the garbage-prio class should vanish. A future enhancement could diff the captured
aggregates against a committed golden (like Tier-1's `clean_doubles.aggregates.json`), turning the
self-test into a true regression check.

**Manual residue (cannot be removed at this tier):** a human must launch the emulator, load a save that
is **past onboarding** (battles need a valid field/player state — the self-test can't run from a cold
title screen), open ZL+ZR (or boot with the flag), press the button, and — unless scripted-input lands
— input the short move script. That residue is the seam Tier 3 would try (and fail, see below) to close.

**Effort note (from `dev-tooling.md`):** "~1 small source file, no new RE" — it's almost entirely reuse
of compiled-in primitives. Recommend it as the immediate follow-up after Tier 1 ships.

---

## 4. Tier 3 — full headless E2E — OUT OF SCOPE (recommended)

A "true" E2E would boot the emulator headless, drive inputs to reach and play a battle, capture the
log, and assert on it — all unattended in CI.

**The wall:** the verified run target is **stock Ryujinx 1.2.0**, which `dev-environment.md` states
plainly has **no headless boot path** — "launch is GUI-driven each cycle." There is no supported
command-line "boot title, run, exit" mode to hang automation off of. Every cycle needs the GUI:
register title + update (v1.3.0), Enable Internet Access (for the logger), then a manual launch.

**Even if booted, input automation is brittle:**
- Inputs would have to be synthesized at the OS/GUI level (the in-game ImGui Toolbox takes mouse via
  Ryujinx touchscreen emulation, but reaching it and playing a battle still means timed, screen-state
  scripted input).
- It is inherently **timing- and frame-dependent** (load times, animations, RNG-driven battle flow),
  the classic flaky-E2E failure mode — high maintenance, low signal.
- It pins CI to a **GUI macOS host with the emulator, firmware, keys, and the registered title** — none
  of which belongs in (or is reproducible in) a normal CI runner.

**Recommendation: OUT OF SCOPE.** Tier 2 already delivers ~90% of E2E's value (real hooks firing on a
deterministic battle, validated host-side) at a fraction of the cost and fragility, while keeping the
one irreducible human step explicit. Revisit only if a headless-capable emulator/run target appears.

---

## 5. CI note

- **Tier 1 is fully CI-able with no emulator.** It is pure host-side Python over committed fixtures
  (`socket_real.log` + synthetic JSONL). A CI job: `pip install pytest jsonschema` →
  `python -m pytest tools/telemetry_analyzer`. It also runs the validator CLI in `--strict` over the
  committed real snapshot as a "known-bug regression" gate (the test that flips green when the mod fixes
  the active-map + prio bugs). This is the layer to wire into CI first.
- **Tier 2 is semi-manual** — it needs the emulator + a past-onboarding save + a human trigger (and,
  until scripted input exists, a short move script). It is **not** CI-runnable; it runs on a developer
  machine on demand, and its *output* (the captured log) is what feeds the CI-able Tier-1 validator.
  The handoff is the file: capture once locally, then optionally commit a fresh snapshot as the new
  `socket_real.log` fixture so CI tracks the latest real capture.
- **Tier 3** — not in CI (see Tier 3).

---

## 6. Open questions for the user to decide

1. **Adopt pytest + jsonschema as dev deps + add `pyproject.toml`?** (Recommended.) Or keep the test
   suite stdlib-`unittest` to preserve the repo's zero-dep posture? This is the one real tradeoff.
2. **Commit a snapshot of `socket.log`** as `tests/fixtures/logs/socket_real.log`? It's the best real
   fixture, but the build tree is gitignored — committing a copy is the proposed fix. OK to commit
   ~452 lines of capture into the repo?
3. **Validator default exit behavior:** non-strict exit 0 (report-only, tolerant like the analyzer) with
   opt-in `--strict` for CI/Tier-2 gating — confirm that's the wanted default.
4. **Schema strictness on unknown fields:** set `additionalProperties: false` (catches typo'd/renamed
   fields early, but breaks the moment the mod adds a new field) or leave open (forward-compatible but
   misses stray fields)? Proposed: open now, tighten per-event once each hook's field set stabilizes.
5. **Validator location:** keep `validate_log.py` beside `analyze.py` (proposed, so it can `import
   analyze` and reuse `iter_events`/`_no_dup_pairs_hook`), or fully standalone with its own parser?
