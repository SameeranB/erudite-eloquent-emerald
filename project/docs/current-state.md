---
last_updated: 2026-06-04T18:00:00Z
last_commit: 0c7fdd8
---

# Current state

**Phase: PHASE 1 DONE ✅ — the in-game post-battle DIAGNOSTIC EVALUATOR works (the vision centerpiece).**
Platform = BDSP/Luminescent; dev loop proven on Ryujinx. The mod is its own private repo
**`SameeranB/erudite-eloquent-mod`**, a **git submodule** at `build/Luminescent_ExLaunch` (HEAD `09a2394`,
upstream=`TeamLumi` pull-only). Built: full telemetry capture (9 events: DMG/START/TURN/SWITCH/MOVE/
FAINT/WEATHER/TERRAIN/HPSET) → in-mod `BattleLog` accumulator → battle-end hook → C++ analyzer (ported
type chart + 3 dimensions) → **ImGui "Battle Debrief" panel + `[DEBRIEF-BEGIN/END]` log block** rendering
COVERAGE/POSITIONING/ENVIRONMENT/VERDICTS. Host **Tier-1 test harness** (`tools/telemetry_analyzer/`:
validator + 32 pytest) auto-confirms captures (last run: 0 issues). Dev tools: Battle Tool + Pokemon Tool
(give/clear/default-party, validation enemies Tyranitar+Politoed @ party level). NSPs in gitignored
`game/`; RE artifacts in `spike/`. **Next: verdict-phrasing polish / player-facing UI, or Phase 2 (Team
Builder #9).** Follow-ups in tech-debt (FAINT KO-cause "other"; unmapped DamageCause ids).

## PLATFORM DECISION — RESOLVED (design-doc v0.1, 2026-06-04)
The spike retired the IL2CPP RE-difficulty risk, so the platform call is made:
- **Base = Luminescent Platinum (BDSP)**, built on the **TeamLumi/Luminescent_ExLaunch** fork
  (officially supported code path) + TeamLumi Gamedata + PKHeX branch for data. BSD-3-Clause.
- **Telemetry = C++ hooks in ExLaunch, added *alongside* TeamLumi's** (not a separate stacked
  rombase module — this resolves the earlier stacked-modules risk by using the supported fork).
- **Mechanics era = inherited Gen 8 + Fairy, no Tera/Mega.**
- **Title = Pokémon Erudite Diamond & Eloquent Pearl.**
- **Build env = Linux/WSL → Docker/VM on Mac** (ExLaunch won't build natively on macOS).
- **Roster RESOLVED:** National Dex, **wild = lowest-evolution (base) forms only**, geographically
  gated by region; legendaries static, trade-evos via story NPCs. See planned-features #7–#8.
- **Go/no-go before scaling:** one empirical readback in a **doubles battle with a spread move**.

## What exists
- `docs/design-doc.md` — full requirements draft (v0.1) for the teaching ROM hack.
- `docs/BDSP Battle-Telemetry MVP.md` — agent-executable spike runbook.
- `docs/spike-checklist.md` — live follow-along status of the spike.
- `docs/codebase_docs/bdsp-telemetry-re.md` — reusable BDSP extraction + hook-target reference.
- `docs/codebase_docs/dev-tooling.md` — fork dev/debug-tooling survey (§B1) + the Battle Tool addition.
- `docs/codebase_docs/dev-environment.md` — build/deploy/run loop, Ryujinx run target, submodule workflow.
- **`build/Luminescent_ExLaunch/`** — the mod fork, now a **git submodule** → private repo
  `SameeranB/erudite-eloquent-mod` (upstream=`TeamLumi`, pull-only). Holds our `main.cpp` walking-skeleton
  edit + the new `src/mod/ui/tools/battle_tool.h` (+ `ui/base/element.h`, `ui/base/window.h`, `ui/ui.cpp`).
  `config.cmake` is gitignored (machine-local LAN IP). `docker/` build env is gitignored.
- `game/` (gitignored) — the two BDSP NSPs extracted for Ryujinx (base + v393216 update = v1.3.0).
- `spike/` (gitignored) — toolchain, extracted dumps, `main_dec`, `global-metadata.dat`, `dump.cs`.

## Assets in hand (verified 2026-06-04)
`~/Downloads/PKMN Lumiscent Platinum/`:
- `Pokemon Brilliant Diamond Base Game.7z` (4.6GB) + `Pokemon Brilliant Diamond v393216.7z`
  (2.7GB) = base + update. **v393216 = 0x60000 = game version 1.3.0.** The spike's NSP prereq.
- `Luminescent Platinum 2.2F.zip` = a working BDSP exefs code-mod (`exefs/subsdk1` + `.ips` on
  `main` + romfs). Proves the exefs-injection + deploy pipeline on the user's setup (they run it).
  Also the design-doc §8 "build on Luminescent" candidate base.
- UI/cosmetic mods (Darker UI, Resaturated, Dechibified) — not relevant to the spike.

`~/Downloads/BDSP Modding/` (all Windows .NET — data/asset side, for curriculum content not the spike):
- Imposter's Ordeal (data editor), BDSP Repacker, BDSP Batch Editor, ev-as (EvScript assembler), UABEA (Unity assets).

## Setup §A — DONE 2026-06-04 (commit d894a17)
Repo initialized; `.gitignore` hardened so game files/keys never commit; docs-only initial commit.
Toolchain installed under `spike/toolchain/` (no sudo): hactool (built, validated), Il2CppDumper
6.7.46, Ghidra 12.1 + JDK17, p7zip, cmake. Dumps extracted to `spike/extracted/` — both **raw NSP**
(C1 hactool unpack required), title IDs `0100000011D90000` (base) + `...0800 v393216` (1.3.0 update).
Keys present at `resources/{prod,title}.keys` (gitignored). devkitPro absent — only needed at C7.

## Blocker
**One manual gate before C3: install the Ghidra NSO/Switch loader extension** (Ghidra 12.1, no
brew path — File→Install Extensions / gradle build matching the version; see bdsp-research). Needed
for real symbol names instead of `sub_xxxx`. Fallback if painful: apply the Il2CppDumper-generated
Ghidra script to a raw ARM64 import to still recover function addresses (viable for the step-4 test).
Steps C1 (hactool unpack) + C2 (Il2CppDumper) are NOT blocked — can run now.

## Decisions (2026-06-04)
- **Spike targeted vanilla BD 1.3.0** — clean RE difficulty test, not on top of Luminescent.
- **Eventual mod builds ON Luminescent** (RESOLVED) — via TeamLumi/Luminescent_ExLaunch fork,
  telemetry hooks added alongside theirs. Consequence: spike RVAs (vanilla) must be re-derived
  against Lumi's patched `main` (see tech-debt.md).
- Follow-able checklist written: `docs/spike-checklist.md`.

## C1–C2 DONE — 2026-06-04 (~5 min after disk freed)
(Attempt 1 failed only on full disk → silent NCA truncation; user freed ~37GB, re-ran clean.
BD title key was missing from `title.keys`, now appended from the bundled ticket, keyed by
rights ID `0100000011d90800…000d`.)

Artifacts under `spike/work/` (gitignored):
- `main_dec` 76MB — decompressed 1.3.0 NSO (build `94CEAE32…`, magic NSO0 ✓).
- `global-metadata.dat` 12MB — from BKTR-merged romfs (`Data/Managed/Metadata/`), magic 0xFAB11BAF ✓.
- `il2cpp_out/dump.cs` 19MB + `script.json` 46MB + `il2cpp.h` 32MB. Metadata v24.4 / Il2Cpp v24.5.

## C4 — effectively answered from dump.cs (the spike's hard question)
The real difficulty was LOCATING a hookable battle fn seeing {move type, damage, target}. Found
without even opening Ghidra. Battle damage lives in `Dpr.Battle.Logic` (740 blocks) + `Pml.Battle` (106).
**Primary hook target:** `Section_CalcDamage.getCalcDamage(attacker, defender, WazaParam,
TypeAffinity.AffinityID, targetDmgRatio, isCritical, isMigawariExist, out ushort damage)` — **RVA 0x21ADDC0**.
Backups: `Section_SimpleDamage.putSimpleHp(BTL_POKEPARAM, damage, cause, pokeID)` @0x21CC490 (HP-apply
point), `BattleEventLauncher.Event_CalcDamage` @0x1D14710, `Pml.Battle…CalcDamage` @0x1882CA0.
Types to pull: `WazaParam`, `WazaNo`, `BTL_POKEPARAM`, `TypeAffinity.AffinityID`, `BtlPokePos`.

## SPIKE VERDICT — qualified ✅ VIABLE (2026-06-04)
The de-risking question's hard half is answered. **Half 1 (locate a hookable fn exposing
{move type, damage, target}) = PASSED** — `getCalcDamage` @0x21ADDC0 carries all three in one
signature (attacker/defender=target, WazaParam=move, TypeAffinity.AffinityID=type, out damage).
Has an RVA → real body, hookable by rombase's standard method. The stated "real difficulty"
(IL2CPP RE on Mac) took ~5 min, not a weekend.
**Half 2 (hook→log→read back) = ✅ DONE 2026-06-05.** `getCalcDamage` hooked, `DMG` events read back
in a real doubles battle; **fires once per target for spread moves** (the call-path caveat — closed),
effectiveness correct, no crash. The spike is fully validated end-to-end, not just on paper.

**Consequence:** BDSP path VIABLE → **platform DECIDED: BDSP/Luminescent** (design-doc §8.2 now
RESOLVED). Decomp candidates (pokeemerald-expansion, pokeplatinum) dropped from the live plan,
retained only for the record. See PLATFORM DECISION block above.

**Reusable knowledge captured:** the extraction pipeline + battle hook targets the eventual
telemetry layer depends on are now in `docs/codebase_docs/bdsp-telemetry-re.md` (NSP→symbols
steps, gotchas, `getCalcDamage` @0x21ADDC0 + backups, types, and the RVA build-pinning caveat).

## Next action
Real RE difficulty is past. Remaining = engineering:
1. (Optional) C3 Ghidra import for deeper inspection of `getCalcDamage` — the NSO loader gate
   matters less now since dump.cs already gave the RVA + signature. Skip unless needed.
2. ~~Build env + devkitPro.~~ **DONE 2026-06-04** — `docker/` build env (image `exlaunch-build:latest`,
   pinned `devkitpro/devkita64:20241023`); fork cloned to `build/Luminescent_ExLaunch/`. **Base RomBase
   compiles end-to-end** → `subsdk9` + `main.npdm`. Driver: `docker/build.sh`. See `dev-environment.md`.
3. ~~Re-derive RVAs on Lumi's patched `main`.~~ **DONE 2026-06-04** — RVAs hold verbatim on Lumi
   2.2F (IPS+subsdk overlay, no relocation, vanilla metadata; `dump.cs` byte-identical).
4. ~~Dev-loop bootstrap (walking skeleton).~~ **✅ DONE 2026-06-04 — full edit→build→deploy→run→observe
   proven.** A custom log line added in `main.cpp` was compiled in the Docker env, deployed to Ryujinx
   1.2.0 (mods/contents/`0100000011D90000`, subsdk9+main.npdm, no .ips), and observed live over the
   logger (`192.168.1.5` — host LAN IP, not loopback) with `RomBase Loaded!` + `Detected version: 1.3.0`.
   Setup done: firmware (from Steam Deck), NSPs registered as v1.3.0 (in-project `game/`), Internet Access on.
5. **§B Dev-tooling + scoping (user redirect 2026-06-04).** **§B1 survey ✅ DONE** —
   `codebase_docs/dev-tooling.md`: fork has a rich ImGui debug menu (already on in our Debug build) +
   working battle-setup wrappers + a wild-battle recipe + DOUBLE-rule forcing. Triggering battles on
   demand = **mostly reuse**. **§B1a Battle Tool — ✅ DONE + VERIFIED IN-GAME:** "Give Player Party" +
   "Start Doubles Battle" buttons; a wild double renders (empty party was the earlier crash; trainer-
   doubles not needed). **On-demand battle trigger now works** — telemetry iteration unblocked. Next:
   §B2 quantify telemetry data requirements, then §1 coverage hook. See `planned-features.md` §B.
   ⚠️ Our fork edits live under gitignored `build/` — UNTRACKED; see tech-debt before more code.
6. ~~Coverage hook + readback gate.~~ **✅ DONE + VERIFIED IN-GAME 2026-06-05** (submodule `558fc2e`).
   `getCalcDamage` trampoline emits `DMG` JSONL; in a doubles battle it **fires per-target for spread
   moves** (Surf → 2 lines, ratio 3072), effectiveness correct, no crash. Closes spike C6–C8. Schema:
   `codebase_docs/telemetry-event-log.md`.
7. **NEXT (user roadmap 2026-06-05) — Phase 1: the feedback loop.** Build the analyzer + **in-game
   end-of-battle feedback** so any Battle-Tool battle yields a verdict at battle end. Capture so far:
   `DMG` ✅, `START` ✅, `HPSET` ⚠️ dormant. Remaining-event hook targets (`TURN`/`SWITCH`/`WEATHER`/
   `TERRAIN`/`MOVE`/`FAINT`) **LOCATED** (RVAs in `bdsp-telemetry-re.md`); next to implement —
   **`TURN` first** (gives every event a real `t` via a mod-side `s_turn`). Also: re-point HPSET at the
   real move-damage HP-apply op (still to locate); `types` dedup. **Offline coverage analyzer BUILT**
   (`tools/telemetry_analyzer/`, parent `97a5441`) — computes coverage aggregates from the JSONL.
   **Phase 2: the Team Builder item** (#9). Execution via general-purpose agents (ii:implement doesn't
   fit C++); PM scopes + verifies, does not hand-code.

## Decision this gated — CLOSED
Spike verdict picked the platform: **✅ found → BDSP/Luminescent chosen** (telemetry = "more
hooks of the same kind"). One gate remains before *scaling* the telemetry: the doubles-spread
readback (above). `getCalcDamage` serves the **coverage** diagnostic only — **environment**
(field/weather-state hook) and **positioning** (switch/party hooks) are still to be located,
same technique.
