---
last_updated: 2026-06-04T18:00:00Z
last_commit: 0c7fdd8
---

# Planned features

Ordered by dependency. **Platform now chosen — BDSP/Luminescent** (design-doc §8.2). Build on
the **TeamLumi/Luminescent_ExLaunch** fork (+ Gamedata + PKHeX branch), Linux via Docker on Mac.
**Done this session:** §A dev-loop bootstrap (✅ proven on Ryujinx), §B1 dev-tooling survey,
§B1a on-demand Battle Tool (✅ verified in-game), and mod source-control (git submodule).
**Immediate next task = §B2 — quantify the telemetry data requirements**, then the `getCalcDamage`
coverage hook + doubles-spread readback gate (§1, §0).

## 0. BDSP telemetry spike — qualified ✅ PASSED (hard half), 2026-06-04
De-risking spike, not a feature. **Locate-a-hookable-fn half PASSED** — `getCalcDamage`
@0x21ADDC0 exposes `{move type, damage, target}` in one signature (found from `dump.cs`,
~5 min, not the budgeted weekend). The **hook→log→read-back half (C6–C8) is deferred**
(held by user decision, low-risk plumbing on BDSP_rombase + a proven deploy pipeline).
Verdict: **BDSP viable**, which keeps the later-gen/3D base alive for the platform call.
- [x] Extraction pipeline working (NSP→`dump.cs`/`il2cpp.h`/`script.json`).
- [x] Battle hook targets located (see `codebase_docs/bdsp-telemetry-re.md`).
- [x] **Empirical hook→log→read-back (C6–C8) — DONE 2026-06-05.** `getCalcDamage` hooked, DMG events
  read back in a doubles battle; **fires per-target for spread moves** (the open question), effectiveness correct.

Reference for everything reusable from the spike:
`docs/codebase_docs/bdsp-telemetry-re.md`. Runbook: `docs/BDSP Battle-Telemetry MVP.md`.

---

## A. Dev-loop bootstrap (walking skeleton) — ✅ DONE 2026-06-04

Before any telemetry, prove the full developer loop end-to-end with a **trivial** change:
**edit → build → deploy → run → observe**. This is plumbing, not a feature, but it gates
everything. Most pieces exist; the unproven half is deploy→run→**observe**.

**Decisions (2026-06-04):**
- **Run target = Ryujinx-successor emulator** (how the user runs Luminescent today) → build target
  **`RomBase_release_ryujinx`**, deploy into the emulator's LayeredFS/mod dir for title `0100000011D90000`.
- **First observable signal = rombase debug logger line** — the same channel telemetry will use, so
  this builds the real readback plumbing first (not just a visual). The fork ships
  `scripts/logger_server.py` + a logger/FTP toggle in `config.cmake`.

**Steps:**
- [x] Clone `TeamLumi/Luminescent_ExLaunch` → `build/Luminescent_ExLaunch/`; Docker build env; base
  RomBase compiles → `subsdk9` + `main.npdm` (see `codebase_docs/dev-environment.md`).
- [x] `config.cmake` written: logger on (`127.0.0.1:3080`), Ryujinx target, Diamond variant.
- [x] Trivial edit added (`>>> WALKING-SKELETON-A v1 <<<` in `src/mod/main.cpp`); rebuilt; verified
  baked into `subsdk9` via `strings`.
- [x] `logger_server.py 3080` stood up; **host receive-half proven** (captured the line over loopback).
- [x] Deploy staged: `subsdk9`/`main.npdm`/`.ips` in `~/Library/Application Support/Ryujinx/mods/contents/0100000011D90000/RomBase/exefs/`.
      **subsdk9-ALONE** (do NOT also ship Lumi's `subsdk1` — different loader slots, would double-hook). Lumi romfs not needed for the banner.
- [x] **USER (GUI, one-time):** firmware installed (from Steam Deck) · BDSP NSPs registered as v1.3.0
      (extracted to in-project `game/`) · **Enable Internet Access** on.
- [x] **Logger IP fix:** `127.0.0.1` → host LAN IP **`192.168.1.5`** (Ryujinx guest loopback ≠ host);
      rebuilt + redeployed. Deploy = `subsdk9` + `main.npdm` only (NO `.ips`).
- [x] Booted → logger received `RomBase Loaded!` → **`>>> WALKING-SKELETON-A v1 <<<`** → `Detected version: 1.3.0`.
- [x] **Loop closed** — our `main.cpp` edit compiled, deployed, and observed live = edit→observe round-trip proven.

**Status: ✅ DONE. Dev loop works end-to-end.** Findings folded into `codebase_docs/dev-environment.md`.

**Notes:**
- **Data repos deferred:** TeamLumi Gamedata + PKHeX branch (design §1) not needed yet — content phase.
- Disk ~29 GiB free (NSPs extracted into `game/`). Source `.7z` still in Downloads (~7 GB, deletable).

**Next: NOT the hook yet — §B scoping + dev-tooling survey first (see below).**

---

## B. Dev-tooling survey + deeper scoping — THE IMMEDIATE NEXT TASK (2026-06-04)

Decision (user, 2026-06-04): **do not jump into the `getCalcDamage` coverage hook yet.** The design
is still a "very rough idea" — we need to dive deeper to **understand and quantify** the changes
before building the telemetry system. And building/iterating on telemetry realistically needs
**dev tooling to trigger battles on demand** (esp. doubles + spread moves) — playing through the
game each cycle is untenable given the GUI-bound, no-headless Ryujinx loop.

**B1 — Survey existing dev/debug tooling — ✅ DONE 2026-06-04.** Full findings in
`codebase_docs/dev-tooling.md`. Headlines:
- Fork ships a rich **ImGui debug menu** (ZL+ZR): give-Pokémon (+4 moves), items, warp, flag/work
  editor, money/dex, model/anim debug. All `#if DEBUG_BUILD` — **our `docker/build.sh` Debug config
  already enables it** (confirmed in §A). No "Start Battle" control exists.
- **The win:** the fork already has working C++ battle-setup wrappers + a worked wild-battle recipe
  (`sp_wild_battle_set_extra.cpp`: `CreateSimpleParty`→`SetupBattleWild`→`EncountStart`) and already
  forces DOUBLE rule (`trainer_double_battle.cpp`). So "trigger a battle on demand" = **mostly reuse**.
- IV/EV/ability/nature setters exist as script-command helpers (`AddPokemonUIExtra`, `SetIndividualValue`, …).

**B1a — On-demand doubles battle trigger — ✅ DONE + VERIFIED IN-GAME 2026-06-04.**
- **"Battle Tool"** header in the BDSP Toolbox (ZL+ZR): two enemy slots (species/level/4 moves), a
  **"Give Player Party"** button (4 preset Lv50 mons w/ real moves), and **"Start Doubles Battle"**.
  Launch mirrors `SpWildBtlSetExtra`: `CreateSimpleParty` → `SetWaza` → `SetupBattleWild` →
  `param->fields.rule = BTL_RULE_DOUBLE` → `EncountStart`. Player side = current party. Both log.
- **Verified:** wild-double renders correctly. The earlier crash was an **empty player party** —
  "Give Player Party" fixes it. Trainer-doubles fallback **not needed**.
- Files (under gitignored `build/Luminescent_ExLaunch/`): new `src/mod/ui/tools/battle_tool.h`; edits to
  `ui/base/element.h`, `ui/base/window.h`, `ui/ui.cpp`.
- Build gotcha: NSO back-ref-compresses strings — verify baked-in strings in the linked ELF
  (`build/RomBase_Diamond`), not in `subsdk9`.
- ⚠️ **Our fork edits are NOT version-controlled** (they live under gitignored `build/`). See tech-debt
  — decide a source-control home for the mod code before more accumulates.

**B1b — Dev-tool cleanup + validation-tuned default enemies (queued 2026-06-05, user):**
- **Remove "Give Player Party"** from the Battle Tool — party-building moves to the Pokemon Tool.
- **Add "Clear Party"** to the Pokemon Tool — releases all mons currently in the player party.
- **Default enemy duo = a real validation pair** (replaces the throwaway Bulbasaur/Charmander defaults):
  - 2 coherent doubles mons; **level = max level in the player's current party** (read at battle launch, not fixed).
  - Collective moveset exercises the whole telemetry system: a **spread move** (per-target DMG), a
    **weather move** (Rain Dance → WEATHER), a **terrain move** (→ TERRAIN), **type variety** giving both
    super-effective and resisted hits (effectiveness/coverage), and mixed phys/spec/status + a priority move
    (MOVE fields). Putting weather/terrain on the *enemy* lets the AI trigger WEATHER/TERRAIN — supersedes
    Agent A's "weather move on Give Player Party" approach.

**B2 — Deepen + quantify the telemetry design (after B1):**
- Turn the "rough idea" into concrete data requirements: exact events, fields, and per-diagnostic
  (environment / coverage / positioning) inputs; what each gym's debrief actually needs.
- Map those to hook targets (coverage = `getCalcDamage`; environment/positioning hooks still to
  locate) and to the dev-tooling needed to exercise them.

Only after §B do we write the first telemetry hook (§1).

---

## The build (platform chosen)

### 1. Post-battle analysis layer — the centerpiece
- **§B2 schema DONE** → `codebase_docs/telemetry-event-log.md` (capture-first, JSONL, omniscient,
  per-turn snapshots). **Coverage `DMG`-event hook on `getCalcDamage` — ✅ BUILT + VERIFIED IN-GAME
  2026-06-05** (submodule `558fc2e`): emits DMG JSONL, fires per-target for spread moves, effectiveness
  correct. **`START` team-snapshot hook ✅ VERIFIED 2026-06-05** (submodule `96737de`) — full both-teams
  detail. **`TURN`/`SWITCH`/`MOVE`/`FAINT` ✅ firing + verified 2026-06-05** (submodule `e55a1ec`); real
  turn index `t` now on every event. **`WEATHER`/`TERRAIN`** hooked, unverified (need a weather/terrain
  test move). **`HPSET` DORMANT** — wrong target. Capture is ~8/9 events live. Follow-up fixes (tech-debt):
  TURN active-map dup keys, MOVE `prio` offset, `types` dedup, locate the move-damage HP-apply for HPSET.
  **With capture this complete, Phase 1's next move = grow the analyzer + wire in-game end-of-battle feedback.**
- **Phase 1 build decisions (user, 2026-06-05):** analysis runs **in-mod (C++)**; **all 3 dimensions**
  (coverage + positioning + environment); displayed in an **ImGui "Battle Debrief" panel** that pops at
  battle end for any dev-menu battle. Architecture: an in-mod accumulator the event hooks feed (reset on
  START), a **battle-end hook** (to locate) triggers the analyzer → renders the debrief. The host
  `tools/telemetry_analyzer/` is the **reference implementation** (port its math + type chart to C++).
  Diagnostic, not move-by-move. Verdict phrasing refined after the raw aggregates render.
- **✅ PHASE 1 DONE — the post-battle diagnostic evaluator runs in-game (2026-06-05, submodule `09a2394`).**
  In-mod `BattleLog` accumulator → battle-end hook (`BattleProc.UpdateMainFinalize` @0x187DA00, all outcomes)
  → C++ analyzer (ported type chart + 3 dimensions) → ImGui "Battle Debrief" panel + `[DEBRIEF-BEGIN/END]`
  log block. Verified: real debrief (COVERAGE Fighting 409/Rock 118, POSITIONING KO sequence, ENVIRONMENT
  SAND/GRASSY, VERDICTS "Leaned heavily on Fighting", "Carried but never used: …"). Validator clean (0 issues).
  **The vision centerpiece exists.** Follow-ups (tech-debt): FAINT KO-cause shows "other" (refine
  attribution); a few unmapped DamageCause ids; verdict-phrasing polish; player-facing UI (vs debug ImGui).
- **Near-term goal (user roadmap 2026-06-05): the working feedback loop = any battle launched via the
  dev menu (Battle Tool) produces feedback AT BATTLE END.** So we build the analyzer + an in-game
  end-of-battle feedback output, driven/tested through the dev menu — not just offline JSONL. Capture
  stays broad; the dev-menu→end-feedback path is the harness. This is Phase 1 before the Team Builder (#9).
- Battle-event logging: moves+types, per-type damage dealt/taken, switches+timing,
  field/weather state, KOs, player bench.
- Post-battle analyzer → aggregate diagnostics (environment value differential,
  defensive/offensive coverage gaps, matchup-quality-over-time, bench utilization).
- Maps patterns → thematic verdicts across 3 dimensions (environment, coverage, positioning).
- Practice fights surface one concept; leader fights surface all of the gym's. Post-battle only.
- On BDSP/Luminescent: **C++ hooks in ExLaunch**, added *alongside* TeamLumi's existing hooks
  (don't duplicate). The coverage hook is spike-validated.
- **Coverage hook KNOWN** (spike output): `Section_CalcDamage.getCalcDamage`
  (move/type/damage/target in one call), cross-check via `Section_SimpleDamage.putSimpleHp`
  (HP-apply). Full target list, types, and the RVA build-pinning caveat in
  `docs/codebase_docs/bdsp-telemetry-re.md`.
- **Still to locate (same technique, not yet done):** `getCalcDamage` serves **coverage** only.
  **Environment** diagnostic needs a field/weather-state hook; **positioning** needs switch/party
  hooks. Plumbing caveat: `out damage` is empty at entry → use a wrap/post-hook to read it.
- One open behavioral item: confirm the coverage hook fires **per-target for spread doubles moves**
  (matters for the VGC-doubles curriculum) — this is the go/no-go readback gate.
- Note: hook RVAs were found on **vanilla BD 1.3.0**; they must be **re-derived under
  Luminescent's patched `main`** (pin to signatures/namespaces, re-run the pipeline). See tech-debt.

### 2. Gym arc / curriculum (8 gyms + E4 + postgame)
- Singles G1–3 (fundamentals/tempo/attrition) → doubles G4–8 (doubles/speed control/weather/support/team building).
- Per gym: ~4 concepts, one per non-leader trainer; per-trainer fixed teams built to surface each concept.
- Practice = post-battle concept advice. Leader = own team + debrief + grade decoupled from win/loss.

### 3. Fixed-team practice battles
Reuse a rental/temp-party pattern (e.g. Platinum Battle Factory) to swap fixed team in, restore player team after.

### 4. Postgame ladder
Reuse Battle Tower / Battle Frontier facility as world-champion ladder. Low-risk.

### 5. Team-prep QoL — mostly FREE on BDSP/Luminescent
Destiny Knot, Bottle Caps/Hyper Training, Mints, modern EV training, IV checker are **native
on Gen 8** (and Luminescent layers its own QoL) — so the punishing-grind problem largely doesn't
arise. No backport needed (unlike the dropped decomp paths). Verify coverage against the curriculum.

### 6. Standard content
Gym maps & scripts, NPC tutors, trainer/team data, all lesson/advice/debrief text.

### 7. Base-form-only wild encounters (roster mechanic) — RESOLVED 2026-06-04
The roster decision *is* a mechanic, and it reinforces Strand B (raising your own team): the
wild only gives you weak base forms, so every viable competitive Pokémon must be **raised and
evolved by the player**. The mechanic *is* the lesson.

**Rule:** wild encounters spawn **only the lowest evolution stage** of each line. If a line has
a **baby form**, the baby is what spawns (Pichu not Pikachu, Igglybuff not Jigglypuff, Riolu,
Azurill, Budew, Tyrogue, Elekid, Magby, Smoochum, Bonsly, Mime Jr., Happiny, Munchlax, Mantyke,
Wynaut, Chingling, Cleffa). Single-stage Pokémon spawn as themselves.

**Lore frame:** Pokémon are born in their baby form (if they have one) and evolve only through
**strong bonds with trainers + challenges they wouldn't face in the wild** — so no fully-evolved
Pokémon exist in the wild. Friendship evolutions (Pichu→Pikachu) literally encode the bond rule;
lean on that narratively.

**Roster = National Dex, geographically gated:** later parts of the map host later regions'
Pokémon (Kanto/early → … → Paldea, mapped onto the Sinnoh route progression). Early routes =
weak early base forms; the dex widens as you progress.

**Decisions:**
- **Single-stage handling** [RESOLVED]: ordinary single-stage mons (Tauros, Lapras, Skarmory…)
  spawn in the wild as-is; **legendaries/mythicals are static/scripted encounters only** (never random grass).
- **Scope of the rule** [wild-only]: trainer/leader fixed teams and the player's raised team can
  be fully evolved — the base-form restriction applies to **wild encounters only**.

**Build work:** rewrite every route's wild encounter table to base-forms + region gate (BDSP data
tables — Imposter's Ordeal / Batch Editor); build a canonical base-form map across the National
Dex (incl. baby forms); define the region→map-area ordering.

**Open sub-items:**
- Exact **region→Sinnoh-area ordering** (which routes host which generation's base forms).
- **Curriculum pacing:** the base-form pool reachable by each gym must let the player raise a
  viable team for that gym's concept (esp. doubles gyms G4+ need evolved mons in time). Cross-check
  encounter gating against the gym syllabus + evolution timing.

### 8. Special-evolution NPCs (trade-evo replacement) — RESOLVED 2026-06-04
Trade evolutions (Machoke→Machamp, Kadabra→Alakazam, Haunter→Gengar, Graveler→Golem, etc.) can't
rely on real trading in a single-player hack. Instead of silently patching them to item/level evos,
add **dedicated NPCs that perform each such evolution**, wrapped in **small story beats** so the
evolution feels earned and special. On-theme: the NPC encounter *is* the "challenge not faced in
the wild" that the lore says triggers evolution.

**Build work:** identify all trade-evo (and trade-item-evo: Slowking, Politoed, Steelix…) lines;
script one NPC/event per line (or a themed facility); write the story beats; wire the evolution
trigger. Pairs with the evolution-method data edits.

### 9. Team Builder item (user roadmap 2026-06-05) — Phase 2, after the battle feedback loop (#1)
**Design spec: `codebase_docs/team-builder-design.md`.** Key insight captured there: the telemetry
`START` event already emits the exact per-mon record the Builder needs, so #1 and #9 **share one
team-analysis engine** (the `tools/telemetry_analyzer/` type-chart + coverage/role math is its prototype).
A **special key item** that opens a team build-and-evaluate tool. Strand B's centerpiece (teaching
team prep), and the static/pre-battle complement to the dynamic post-battle evaluator (#1).
- **Build teams easily** — assemble/edit a team in-tool.
- **Per-mon detail view** — ability, types, moves, stats, etc.
- **Per-mon synergy eval** — moveset × stats × ability coherence (e.g. physical attacker carrying
  special moves; ability unused by the set).
- **Team-level eval** — type coverage (offensive + defensive), role balance, and **risks/weaknesses
  surfaced** (shared threats, 4× weaks, speed gaps). ("de-risks" = call out what threatens the team.)
- **Shared analysis core:** type-coverage + role logic overlaps the #1 evaluator's coverage/positioning
  diagnostics — build one team-analysis engine both consume. Ties to Gym 8 (Team Building) curriculum.

**Open sub-decisions (for when we reach it):**
- **UI surface:** reuse a fast ImGui-style overlay (like the dev menu) vs a proper player-facing native
  menu (much bigger build). The dev-menu ImGui is debug-only; a shipped player tool likely needs real UI.
- **Availability:** key item from early game (always usable) vs unlocked/gym-gated.
- Confirm "de-risks" = surface team risks/threats (assumed).

---

## Deferred
- Standalone loaner/sandbox drill teams.
- Mid-battle dialogue / live callouts — **dropped** (post-battle only).
- "Bring 4 of 6" / team preview — **dropped** (full-team format throughout).

## Open decisions (from design-doc §8)
- *(none — all §8 decisions resolved. Roster scope resolved 2026-06-04, see #7 below.)*

### Resolved this round (design-doc v0.1, 2026-06-04)
- **Roster scope** [RESOLVED 2026-06-04]: **National Dex**, gated by a new wild-encounter rule —
  see feature **#7. Base-form-only wild encounters** below.
- **Mechanics era** [RESOLVED]: inherited **Gen 8 + Fairy, no Tera/Mega** (Luminescent avoids gimmicks).
- **Platform/base** [RESOLVED]: **BDSP/Luminescent** — build on TeamLumi/Luminescent_ExLaunch fork
  (officially supported; resolves the stacked-modules risk) + Gamedata + PKHeX branch. Decomp
  candidates dropped. Build env = Linux/WSL via Docker/VM on Mac. BDSP data tooling (Imposter's
  Ordeal, Repacker, Batch Editor, ev-as, UABEA) on hand for content — all Windows .NET (Wine/VM).
- **Working title** [RESOLVED]: **Pokémon Erudite Diamond & Eloquent Pearl.**
- **Evaluation granularity** [RESOLVED]: middle/diagnostic (environment, coverage, positioning;
  no move/turn references).
