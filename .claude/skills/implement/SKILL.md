---
name: implement
description: Project-local implement skill for the pokeemerald-expansion base (GBA decomp). Routes decomp C / poryscript / data game work to explore-allowed general-purpose agents, and host-side tooling (ruleset importer, analyzers) to Python/TS agents. Use when the user signals readiness to build ("implement", "go ahead", "build it"). Do NOT use for exploration, curriculum/content design, or ROM-hack locate passes.
argument-hint: "[feature-slug]"
user-invocable: true
---

# Implement — pokeemerald-expansion base

Project migrated OFF Pokémon BDSP/ExLaunch ONTO **rh-hideout/pokeemerald-expansion** (Gen 3 GBA decomp, Gen 9 roster/mechanics). See `.ii/specs/base-migration/plan.yaml` for the product decision + de-risk research. This skill routes build work on the NEW base.

> **Legacy BDSP note.** The old ExLaunch C++ submodule (`build/Luminescent_ExLaunch/`) and `tools/telemetry_analyzer/` are ARCHIVED — not the active target. Their FEATURES are being ported as *concepts* (design reused, code not). Do not build new work against the BDSP surface. Prior skill content lives in git history if a port needs the old design.

**Cadence — batch per chunk (in-game verify is expensive).** User verifies in-game once per *chunk*, not per change. Dispatch ONE agent to build several related features → one `make` → one `.gba` → one combined in-game verify. Agents NEVER boot the emulator — the user does. Commit per logical unit after the chunk verifies.

---

## Milestone 1 — bootstrap (do this FIRST, before any feature work)

The pokeemerald-expansion fork does not exist in this repo yet. M1 stands it up.

Bootstrap task (general-purpose agent, explore allowed — it's shell/env discovery):
1. Clone **rh-hideout/pokeemerald-expansion** (current stable line, 1.11.x) directly into **`game/`** as a HARD FORK — remove the upstream `.git`, track as normal files in this repo. NOT a submodule; NO upstream syncing. Parent repo keeps `docs/` + `.ii/`.
2. Toolchain (macOS Apple Silicon, native — no Rosetta): install devkitPro via `dkp-pacman`:
   `sudo dkp-pacman -Sy && sudo dkp-pacman -S gba-dev devkitarm-rules`
   `brew install coreutils` (required by the expansion test system).
3. First build: `make -j$(sysctl -n hw.ncpu)` → produces a `.gba` ROM.
4. Hand the `.gba` to the user to boot in **mGBA** (`brew install mgba`, native arm64).
5. Verify in-game: title screen + one battle to confirm Gen 9 meta present (a modern species / Terastal).

M1 acceptance = clean documented Mac build + boots in mGBA + Gen 9 mechanics confirmed.
Mac gotchas to embed: zsh PATH/env (not bash); `nproc` absent → use `sysctl -n hw.ncpu`; source profile in fresh shells if tools "disappear".

---

## Surface A — decomp game work (C, poryscript, data)

### When to use
Any change inside the pokeemerald-expansion tree: battle mechanics/config, dialogue & event scripts, maps, trainer data, the education layer (quiz-skips-battle), ported features (telemetry/team-builder/post-battle evaluator reimplemented in decomp C).

### Agent type
**`general-purpose` with explore permission** — decomp work is discovery-driven (grep the source tree, read config headers, follow script macros). `ii:implement` agents can't explore the C/asm/script tree. Do not use them here.

### Key locations (pokeemerald-expansion)
- `include/config/` — mechanics toggles: `general.h` (`GEN_LATEST GEN_9`), `caps.h` (level/EV caps), `battle.h`, `pokemon.h`, `species_enabled.h` (compile-time roster control).
- `data/scripts/`, `data/maps/*/scripts.inc` — event scripts (`.inc` macro language).
- **Poryscript** (`huderlem/poryscript`, Go binary, native arm64) — high-level scripting → compiles to `.inc`. `if/elif/else`, `while`, `switch`, inline text. Preferred authoring layer.
- `src/data/trainers.party` — trainer teams in **Pokémon Showdown team syntax**.
- **Porymap** (Qt, runs on macOS incl. Apple Silicon) — map/event editor.
- `FEATURES.md`, `docs/install/mac/MAC_OS.md`, `wiki` — authoritative expansion references.

### Idioms (mirror exactly)
- Quiz-skips-battle route mechanic: `multichoice`/`dynmultichoice` → result in `VAR_RESULT` → `switch`/`if`; correct → skip/flag past `trainerbattle`, wrong → fall through to battle. Ordinary poryscript, no engine mod.
- Mechanics generation is `GEN_x`-gated in config headers — flip behavior via config, don't hand-patch battle logic.
- Terastal is implemented (`checkteratype`/`setteratype`, `ITEM_TERA_ORB`, trainer `teraType`) — Gen 9 mechanics available out of the box.

### Build / verify pattern (embed in every Surface-A agent prompt)
```
1. Build:  make -j$(sysctl -n hw.ncpu)   (exit 0; produces .gba)
2. Sanity: confirm the .gba was (re)written; for a text/marker change, grep the ROM
           or the generated .inc for the marker string.
3. Verify: USER boots the .gba in mGBA and confirms the change in-game.
```

### Constraints for every Surface-A agent prompt
- Work only inside the pokeemerald-expansion tree (path fixed at bootstrap).
- Do NOT modify `docs/` or `.ii/` — PM-owned.
- Do NOT commit — PM commits after in-game verify.
- Do NOT boot the emulator — user verifies.
- Back every success claim with real `make` output (exit 0), not "should work".
- If a build error can't be resolved after a genuine attempt: STOP, report exact error.

---

## Surface B — host tooling (ruleset importer, analyzers)

### When to use
Host-side build scripts and analyzers that are NOT part of the ROM build. Primary case: the **competitive-ruleset importer** — consumes pinned `@pkmn/dex` JSON, filters to the ROM's implemented roster/mechanics, emits a committed ROM-native tier/legality table (C header / data file) + manual override layer.

### Agent type
- **Node/TS** (`@pkmn/dex` is a JS/TS ecosystem) → `general-purpose` agent (needs npm + explore).
- Pure-Python stdlib analyzers with a deterministic spec → `ii:implement`.

### Ruleset importer invariants (from base-migration research — embed)
- PIN a fixed `@pkmn/dex` version / Showdown commit SHA. Do NOT track live/monthly tiers.
- Default ruleset: **Gen 9 OU** (expansion has Terastal). Generate output at build time, COMMIT it (reproducible offline builds).
- Maintain a small manual OVERRIDE layer (e.g. `isNonstandard` Paldea mons, unimplemented-mechanic bans). Re-sync deliberately per release, review the diff.
- Licensing: ship MIT notice + "tier data from Pokémon Showdown / Smogon University" attribution. Do NOT bundle Smogon written analyses/sample-set prose.

### Constraints
- Do NOT touch the ROM decomp tree or `docs/`/`.ii/`.
- Verify by running the script and inspecting the generated artifact.
- Node scripts: pin deps, commit lockfile. Python: stdlib-only unless scoped otherwise.

---

## Routing decision tree

```
User says "implement X"
│
├─ Fork not stood up yet? → Milestone 1 bootstrap (general-purpose, explore) FIRST.
│
├─ X touches the pokeemerald-expansion tree (C / poryscript / data / maps / config)?
│    └─ general-purpose (explore allowed), embed Surface-A build/verify pattern.
│
├─ X is the ruleset importer or a host-side analyzer (not in the ROM build)?
│    └─ Surface B — Node/TS via general-purpose, or Python via ii:implement.
│
└─ X spans both? → split sequential: ROM-side first (in-game verify), host tooling second.
```

---

## What NOT to delegate via this skill

- **ROM-hack locate/RE passes** — read-only general-purpose agents; report to PM, PM updates docs.
- **Curriculum / question-bank / story content design** — PM conversation, not agents.
- **In-game verification** — always the user; agents never boot mGBA.
