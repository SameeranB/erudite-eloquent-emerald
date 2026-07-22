---
last_updated: 2026-06-04T18:30:00Z
last_commit: 0c7fdd8
---

# Telemetry event log — capture schema

The data contract for the post-battle diagnostic evaluator (vision centerpiece). Defined in §B2
(2026-06-04). **Status (2026-06-05, submodule `96737de`): `DMG` + `START` IMPLEMENTED + verified
in-game; `HPSET` hooked but DORMANT (wrong target — see below); all other events spec-only.**

## Philosophy: capture-first, decide-display-later
Log **all relevant battle events comprehensively**; design diagnostics/verdicts *offline* against the
captured dataset. Do NOT narrow capture to a verdict we haven't designed. Build order: instrument hooks
→ emit raw events → collect real fights (via the §B1a Battle Tool) → design diagnostics from the data.

## Locked decisions (2026-06-04)
- **Omniscient ground truth** — log *both teams fully*, including mons/moves the player never revealed.
- **Per-turn snapshots** — emit a full field/active/HP snapshot every turn (enables matchup-over-time later).
- **HP as absolute + max** (derive % downstream).
- **Emission = JSON Lines** over the rombase logger (one JSON object per line). One battle = one stream,
  framed by `START`…`END`.
- **No Tera / Dynamax / Mega** — Gen 8, Luminescent avoids gimmicks → schema stays simpler.
- **Coverage is the first dimension served**, but capture is broad (don't re-instrument later).

## Identity model
Every mon referenced as `{"side":"P"|"O","slot":0-5,"pos":0-3|null}` (+ `dex`/`name` where useful).
Stable key = `(side, slot)`; `pos` = on-field battle position in doubles (null when benched).

## Event envelope
Every line: `{"ev":<type>, "seq":<monotonic int>, "t":<turn|null>, ...}`. `seq` orders events within
and across turns; `t` is null for pre-battle (`START`/`LEAD`).

## Event taxonomy + hook source
✅ = feedable by `getCalcDamage` (in hand). ⛔ = needs a hook not yet located (same RE technique).

### Lifecycle
- **START** ⛔(battle-init hook) — `rule`, `weather`, `terrain`, `teams:{P:[…],O:[…]}` where each mon =
  `{slot,dex,name,types[1-2],abil,item,lv,stats{hp,atk,def,spa,spd,spe},moves[{id,name,type,cat}]}`.
- **LEAD** ⛔ — initial `pos→slot` per side.
- **END** ⛔ — `result`, `turns`, `survivors:{P:[slot…],O:[…]}`.

### Turn structure
- **TURN** ⛔(turn-boundary hook) — `weather:{id,left}`, `terrain:{id,left}`, `hazards:{P:[…],O:[…]}`,
  `screens:{…}`, `active:{P:{0:slot,1:slot},O:{…}}`, `hp:{"P0":{cur,max},…}`.

### Actions
- **MOVE** ⛔(move-exec hook) — `user{side,pos,slot}`, `move{id,name,type,cat}`, `targets[…]`, `spread`, `prio`.
- **DMG** ✅ **IMPLEMENTED + VERIFIED** (`getCalcDamage` trampoline, `src/mod/features/telemetry/coverage_dmg.cpp`)
  — `atk{side,pos,slot,dex,types}`, `def{…}`, `move{id,name,type,cat}`, `eff`, `dmg`, `crit`, `spreadHit`,
  `hp{before,after,max}`, `ko`, + raw `targetDmgRatio`. **Confirmed fires per-target for spread moves**
  (Surf → 2 lines, ratio 3072). Caveats: `t`=null (no turn hook yet); `hp.after`/`ko` are projected
  (`before−dmg`) until the `putSimpleHp` @0x21CC490 hook lands; `spreadHit` = `targetDmgRatio<4096`
  (validated); single-type mons emit duplicate type (dedup TODO).
- **NOEFFECT / MISS / PROTECTED / REDIRECTED** ⛔ — `t`, who, why.

### State changes (each: `t` + refs + detail) ⛔ own hooks
- **SWITCH** (`cause`: manual|pivot|forced|faintReplace), **FAINT** (`cause`, `by`),
  **WEATHER**/**TERRAIN** (`to`, `src` mon, `via`: move|ability, `left`),
  **HAZARD**, **SCREEN**, **STAT** (stat, stages, src), **STATUS** (status, src),
  **ABILITY** (trigger), **ITEM** (consumed).

## Example lines (JSONL)
```
{"ev":"START","seq":0,"t":null,"rule":"DOUBLE","weather":"NONE","terrain":"NONE","teams":{"P":[{"slot":0,"dex":3,"name":"Venusaur","types":["GRASS","POISON"],"abil":"Chlorophyll","item":"LifeOrb","lv":50,"stats":{"hp":172,"atk":120,"def":121,"spa":150,"spd":140,"spe":130},"moves":[{"id":34,"name":"SludgeBomb","type":"POISON","cat":"SPEC"}]}],"O":[...]}}
{"ev":"TURN","seq":5,"t":1,"weather":{"id":"NONE","left":0},"active":{"P":{"0":0,"1":1},"O":{"0":0,"1":1}},"hp":{"P0":{"cur":172,"max":172}}}
{"ev":"MOVE","seq":6,"t":1,"user":{"side":"P","pos":0,"slot":0},"move":{"id":157,"name":"RockSlide","type":"ROCK","cat":"PHYS"},"targets":[{"side":"O","pos":0},{"side":"O","pos":1}],"spread":true,"prio":0}
{"ev":"DMG","seq":7,"t":1,"atk":{"side":"P","pos":0,"slot":0},"def":{"side":"O","pos":1,"slot":3},"move":{"id":157,"name":"RockSlide","type":"ROCK","cat":"PHYS"},"eff":2.0,"dmg":96,"crit":false,"spreadHit":true,"hp":{"before":150,"after":54,"max":150},"ko":false}
```

## Coverage dimension — what it consumes
From the above: `START` (types carried + move typings = "answers available"), `DMG` (effectiveness,
damage, attacker side = offense; defender side = defense), `FAINT`. Offensive coverage = player-attacker
`DMG`; defensive gaps = player-defender `DMG` with high `dmg`/`eff`.

## Buildable-now slice (coverage, on `getCalcDamage`)
1. **`DMG` events** from `getCalcDamage` — resolve `BTL_POKEPARAM`→{side,slot,species,types}, read
   `WazaParam`(move)+`AffinityID`(eff)+`out damage`. Confirm per-target firing for spread moves (the
   deferred C6–C8 check) using the Battle Tool.
2. **`START` team snapshot** — needs the battle-init hook (to be located).
Everything else (`TURN`, `SWITCH`, weather, …) is added as its hook is found — the JSONL schema is
fixed up front so capture isn't re-done.

## Implemented events — in-game status (verified 2026-06-05, submodule `2933aa5`; Tier-1 validator clean)
- **DMG** ✅ — fires per-target for spread moves; types deduped.
- **START** ✅ — full both-teams snapshot; types deduped (single-type no longer doubled).
- **HPSET** ✅ FIRES now (`hpset.cpp`, re-pointed to `ServerCommandExecutor.HPMinus` @0x1F1D640 — the
  all-HP-loss apply; `putSimpleHp` was SimpleDamage-only → dormant). Authoritative `hp.after`/`ko`.
  🐛 **`cause` mis-maps:** the `DamageCause`→name table returns wrong names for some values (`UNK` on a
  move KO; spurious `LUNARDANCE` on a 10-HP change). Fix the enum→name mapping.
- **TURN** ✅ valid JSON now (`BTL_POS_NULL` fixed `0xFF`→`5` → benched mons no longer dup-key the
  `active` map). Drives `telemetry::s_turn` → every event has a real `t`.
- **SWITCH** ✅ — `cause` ∈ {LEAD, MANUAL_OR_PIVOT, FAINTREPLACE, UNK} (best-effort; hard-switch vs
  U-turn not separable here — correlate the preceding MOVE).
- **MOVE** ✅ — `prio` fixed (reads `WazaDataSystem.GetPriority` @0x205A210; QuickAttack=1, etc.).
- **FAINT** ✅ — `cause` + `by` attacker resolve.
- **TERRAIN** ✅ verified (Grassy Terrain → `to:"GRASSY"`, player-fired).
- **WEATHER** ⏳ partial: **move-set weather still unverified**, and **ability-set weather is MISSED** —
  Tyranitar's Sand Stream put up sand (TURN shows `weather:SAND`) but no `WEATHER` event fired, so
  `Section_ChangeWeather` doesn't catch ability-on-entry weather. Find the ability-weather path or an
  earlier setter. (Move-set: verify with a Rain Dance.)
- Field caveats: `pos` is the NULL sentinel `5` for ServerCommandExecutor-layer events (HPSET) and
  benched mons — use `slot` as identity. `via` ∈ {MOVE_OR_ABILITY, BATTLESTART}; `TERRAIN.left`=0 (TODO).
- General: `pos` reliable for on-field mons, junk (`5`/NULL) for benched — use `slot` as identity.

## Open / deferred
- Remaining-event hooks (`TURN`, `SWITCH`, `WEATHER`/`TERRAIN`, `MOVE`, `FAINT`) — **targets LOCATED
  2026-06-05** (RVAs + signatures in `bdsp-telemetry-re.md` → "Remaining-event hook targets"); not yet
  implemented. `TURN` is highest-value (gives every event a real `t` via a mod-side `s_turn` counter).
- **HPSET move-damage HP-apply op — LOCATED 2026-06-05** (pending in-game confirm): re-pointed to
  `ServerCommandExecutor.HPMinus(pokeID, value, DamageCause, damageCausePokeID)` @`0x1F1D640` — the
  authoritative apply funneling ALL HP loss (move/weather/status/recoil/item/hazard). Carries applied
  value + cause + attributing pokeID. (`putSimpleHp` was SimpleDamage/residual only → 0 fires.)
- **Offline analyzer EXISTS:** `tools/telemetry_analyzer/analyze.py` ingests the JSONL and computes
  coverage aggregates (offensive/defensive per-type, carried-vs-used, per-opponent answer check).
- Verdict/display design: **deferred by decision** — comes after we have a real captured dataset.
- Storage beyond dev: today = stream JSONL over the logger, collect offline (the analyzer). In-mod
  analyzer + in-game end-of-battle feedback = Phase 1 build.
