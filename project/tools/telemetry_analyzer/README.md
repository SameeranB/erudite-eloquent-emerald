# Telemetry analyzer (host-side) — COVERAGE + POSITIONING + ENVIRONMENT

Offline analyzer that ingests battle telemetry **JSONL** and computes per-battle
**coverage**, **positioning**, and **environment** aggregates. This is a **host-side
(Mac) tool** that runs against captured logs — it is **NOT** part of the C++ mod and
never deploys to the device.

It **computes data only**. It deliberately does **not** author verdict / feedback text —
that is deferred by project decision until a real captured dataset exists.

Stdlib only (Python 3). No pip dependencies.

## Run

```bash
# default: reads build/Luminescent_ExLaunch/socket.log
python3 tools/telemetry_analyzer/analyze.py

# explicit file
python3 tools/telemetry_analyzer/analyze.py path/to/socket.log

# from stdin
cat build/Luminescent_ExLaunch/socket.log | python3 tools/telemetry_analyzer/analyze.py -

# JSON dump of the aggregates instead of text tables
python3 tools/telemetry_analyzer/analyze.py path/to/log --json

# built-in sample (runs with no log present)
python3 tools/telemetry_analyzer/analyze.py --sample
```

If the log is missing or has no events, it falls back to a tiny built-in sample so it
always produces output.

## Events / fields consumed

Per the schema in `docs/codebase_docs/telemetry-event-log.md`:

- **START** — `rule`, `weather`, `terrain`, `teams.{P,O}[].{slot,name,types,moves[].{type,cat}}`.
  Gives the types/moves each side **carried** ("answers available").
- **DMG** — `atk.{side,slot,types}`, `def.{side,slot,types}`, `move.{type,cat}`, `eff`,
  `dmg`, `ko`. Player-attacker rows = offense; player-defender rows = defense.
- **HPSET** — consumed defensively for confirmed KOs (`ko` + mon ref). Schema-only today
  (the `putSimpleHp` hook line in the log is a status message, not a JSON event), so this
  path is exercised but yields 0 on current captures.

- **TURN** — `t`, `weather:{id,left}`, `terrain:{id,left}`, `active:{P:{pos:slot},O:{…}}`,
  `hp`. Drives field-time / matchup-over-time / active-environment turns. ⚠️ The `active`
  map currently includes benched mons at `pos=5`, producing **duplicate JSON keys** — those
  lines are invalid and are **dropped with a warning** (see Robustness).
- **SWITCH** — `in.{side,slot}`, `cause` (LEAD / MANUAL_OR_PIVOT / UNK). Switch count,
  timing, lead identification.
- **MOVE** — counted (`user/move/targets/spread`); `prio` is a known-garbage field, ignored.
- **FAINT** — `mon.{side,slot}`, `cause`, `by.{side,slot}`. KO sequence + attribution.
- **WEATHER / TERRAIN** — `to`, `src` mon, `via`, `left`. Set-events + presence-by-side.

LEAD / END / HAZARD / SCREEN / STAT / STATUS / ABILITY / ITEM are not emitted yet and ignored.

## Coverage aggregates computed (per battle)

**Offensive (player attacking):**
- total damage dealt per move-TYPE
- count of super-effective / neutral / resisted / immune hits per type (from `eff`)
- attacking move-types **carried** (START movesets, damaging cats) vs **used** (DMG) vs
  **landed super-effective**; plus `carried_but_not_used` and `used_but_not_carried`

**Defensive (player defending):**
- total damage TAKEN per incoming move-TYPE
- super-effective hits on player mons (the defensive-gap list: type, dmg, mon, mon typing)

**Per-opponent "answer" check (from START teams):**
- for each opponent's defensive typing, whether the player **carries** any move
  super-effective into it (the "no answer to Steel" metric — data, not the sentence),
  and which of those answers were actually used. Uses a built-in Gen 6+ type chart.

**Counts:**
- KOs dealt / taken (from DMG `ko`), plus HPSET-confirmed KOs when present
- turns: real `t` values now observed when TURN events are present

## Positioning aggregates computed (per battle)

From **SWITCH / FAINT / TURN**:
- **switch count + timing** — total, by side, by `cause`; full timeline (t / side / slot / name / cause)
- **lead identification** — switches with `cause=LEAD`
- **KO sequence + attribution** — from FAINT: who fainted, when (`t`), `cause`, and `by` (attacker); plus KOs-by-side
- **per-mon field-time / bench utilization** — which `(side,slot)` appeared on-field across TURN
  snapshots (real positions, `pos!=5`) vs rostered-but-never-on-field
- **matchup-over-time** — active typings per turn (TURN active map joined to START typings).
  Degrades gracefully: when TURN lines are dropped (dup-key bug) it reports the lost turns
  and a `coverage_note` instead of crashing.

## Environment aggregates computed (per battle)

From **WEATHER / TERRAIN / TURN**:
- **set-events** — what (`to`), who (`src` mon, resolved to name), when (`t`), `via`, `left`
- **turns each weather/terrain id was active** — derived from TURN snapshots' `weather.id` /
  `terrain.id`, with the set of `left` values seen
- **environment-presence per side** — who set what (P vs O)
- **thin-data notes** — flags no set-events captured, TERRAIN `left`=0, all-NONE captures, and
  the case where every TURN snapshot was dropped (blocking active-turn derivation)

## Robustness

- Strips the logger's `[<ip>] ` prefix; keeps only lines parsing as JSON objects with an
  `ev` field; ignores banners / `RomBase Loaded!` / hook-install messages / garbage.
- Segments battles on `START` (seq resets). A **leading partial battle** with no START is
  analyzed with a warning (its team-dependent metrics are skipped).
- Tolerates known-rough fields: `t:null`, projected `hp.after`/`ko` in DMG, duplicate
  single-type entries like `["Fire","Fire"]` (deduped on read), `prio` garbage in MOVE, and
  missing fields.
- **Duplicate-key TURN lines** (the documented `active`-map benched-mon bug, e.g.
  `{"5":2,"5":3,"5":4}`) are detected via a strict `object_pairs_hook`, **dropped with a
  warning**, and attributed to their battle (Python's default decoder would silently keep
  only the last value). The dropped line's turn number `t` is still salvaged for coverage-loss
  accounting. Such lines are NOT buffered for reassembly (they are complete, just invalid).
- Reassembles a **fragmented START** line best-effort: a line that starts like JSON but
  fails to parse is buffered and retried with the next line appended.

## Known-thin / blocked (TODO — needs mod-side fixes, not analyzer work)

- **matchup-over-time + field-time are BLOCKED on the TURN `active`-map dup-key bug.** Every
  TURN line in the current capture is dropped as invalid, so these compute to empty with a
  coverage note. The analyzer logic is verified against synthetic clean TURN lines — it will
  populate as soon as the mod filters the `active` map to on-field positions (`pos!=5`).
- **WEATHER / TERRAIN set-events** — none in the current capture (test party ran no weather/
  terrain move; hooks unverified per the schema doc). Active-environment turns also can't be
  derived here because they live on the same dropped TURN lines.
- **TERRAIN `left`=0** — terrain duration is not derivable from `left` yet (always 0).
- **MOVE `prio`** — garbage offset in the mod; the field is ignored (MOVE is counted only).
- **END** — result + survivors + authoritative turn count; outcome correlation (not emitted).
- **HPSET** (real events) — confirmed (non-projected) KOs and accurate remaining HP (dormant hook).
