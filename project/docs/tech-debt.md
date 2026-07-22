---
last_updated: 2026-06-04T18:00:00Z
last_commit: 0c7fdd8
---

# Tech debt

Mod code now exists in the submodule (`build/Luminescent_ExLaunch`): the §B1a Battle Tool, and the
first telemetry hook (coverage / `getCalcDamage`) in progress. Still tracking **risks/decisions**
that become debt if mishandled, plus early implementation notes.

## Live risks (platform now committed to BDSP/Luminescent)
- **IL2CPP RE fragility (now a committed cost, not a maybe).** Platform = BDSP, so the telemetry
  layer depends on hooked addresses from a reverse-engineered Unity binary — brittle across game
  updates. The decomp escape hatch is gone; mitigation is the re-derivation discipline below.
- **Two of three telemetry diagnostics still unhooked.** **Coverage is BUILT + verified in-game**
  (`getCalcDamage` DMG hook, 2026-06-05). **Environment** still needs a field/weather-state hook;
  **positioning** needs switch/party + turn-boundary hooks — same technique, not yet found. Centerpiece
  is 1/3 hooked. **Fix:** re-run the extraction pipeline against those namespaces. Cost: ~1–2h each.
- **Build env = Linux only (now standing).** ExLaunch doesn't build natively on macOS — handled by
  the `docker/` env (built + compile-verified 2026-06-04). Standing cost is now operational: the
  Docker daemon must be up each session (`open -a Docker`), and the toolchain pin (above) must hold.
- **Disk space — watch (was critical, now ~37 GiB free).** The 97%/13 GiB scare cleared (free space
  recovered to ~37 GiB by 2026-06-04). Still a recurring watch: the Docker image is 2.74 GB, and
  extracting the BDSP NSPs (~7 GB) + Lumi romfs (1.2 GB) for the emulator will eat into it. The spike
  already hit a **silent NCA truncation** once on a full disk. **Fix:** `df -h` before any large extract;
  prune dangling Docker layers if needed; don't unpack assets you don't need yet.
- **subsdk loader-slot collision (resolved as a rule, must be honored).** Our from-source build emits
  `subsdk9`; Lumi ships `subsdk1` — **different slots, both hook `nnMain`**. Shipping both = double-hook.
  **Rule:** deploy our `subsdk9` ALONE; never also drop Lumi's prebuilt `subsdk1`. If a future step
  pulls in Lumi's distribution, strip its `subsdk1`. (See `dev-environment.md` → Ryujinx run target.)
- **Iteration is GUI-bound.** Ryujinx 1.2.0 has no headless boot — every test cycle needs a manual GUI
  launch. *Mitigated* by the §B1a Battle Tool (spawn a doubles battle on demand, no walking to an
  encounter) — but the GUI launch + ZL+ZR + clicks per cycle remain.
- **Fork edits version-controlled — RESOLVED 2026-06-04 (git submodule).** The mod now lives in its own
  private repo **`SameeranB/erudite-eloquent-mod`** and is a **git submodule** of this project at
  `build/Luminescent_ExLaunch` (pinned commit). `upstream`=TeamLumi (pull-only; push disabled).
  `clone --recursive` ships both. **Workflow caveat (the standard submodule two-step):** commit + push
  inside the submodule first, then `git add build/Luminescent_ExLaunch` in the parent to bump the pointer
  and commit. `config.cmake` stays gitignored (machine-local LAN IP) → regenerate per machine.
- **Data tooling is Windows .NET only.** Imposter's Ordeal, Repacker, Batch Editor, ev-as, UABEA
  need Wine/VM on Mac for any curriculum-content work. A content-phase cost.

## New risks (2026-06-04, from the base-form-only roster mechanic)
- **Encounter-table rewrite is broad content work.** Every route's wild table must be filtered to
  base-forms + region-gated (National Dex), via BDSP data tables (Imposter's Ordeal / Batch Editor,
  Windows .NET). Large, mechanical, error-prone. **Fix:** build a canonical base-form map once (incl.
  all baby forms) and apply it table-by-table; treat the region→area ordering as a spec input.
- **Curriculum ↔ encounter pacing coupling.** The base-form pool reachable by each gym must let the
  player raise a viable team for that gym's concept (doubles gyms G4+ especially need evolved mons in
  time). If gating is mis-paced, a gym becomes unwinnable with the available pool. **Fix:** cross-check
  encounter gating against the gym syllabus + realistic evolution timing before locking routes.
- **Evolution-method completeness audit.** Catching only base forms means *every* line must be
  completable solo — trade evos route through the new story NPCs (#8), and any other trade/trade-item
  evos must be covered too. A missed line = a permanently un-evolvable Pokémon. **Fix:** audit the full
  National-Dex evolution graph for trade/special methods; ensure each has a path (NPC or method patch).
- **Trade-evo NPC content cost.** ~30+ trade/trade-item lines each want a scripted NPC + story beat.
  Real content + EvScript work, not a data toggle. **Fix:** consider a shared themed facility to amortize
  scripting while keeping per-line story flavor.
- **Region→map-area ordering undefined.** Which Sinnoh routes host which generation's base forms is an
  open sub-decision that **gates** the encounter-table rewrite. **Fix:** define the ordering spec first.

## New risks (2026-06-04, from the BDSP telemetry spike)
- **RVA build-pinning fragility — DOWNGRADED 2026-06-04 (verified unchanged on Lumi 2.2F).**
  The hook RVAs (`getCalcDamage` @0x21ADDC0, etc.) are pinned to vanilla BD 1.3.0 build
  `94CEAE32…`. The earlier worry that **Luminescent's patched `main`** would shift them is
  **empirically false for 2.2F**: Lumi is an IPS32 + `subsdk1` overlay (155 in-place byte edits,
  no relocation) reusing vanilla metadata → `dump.cs` byte-identical, all RVAs hold verbatim.
  **Remaining exposure is narrow:** RVAs still shift on a **game-version update** (or a future Lumi
  rebase to a new build). **Fix unchanged:** pin telemetry to method *signatures + namespaces*; the
  extraction pipeline (`codebase_docs/bdsp-telemetry-re.md`) re-derives addresses per binary version.
  Cost: ~1–2h, only when the underlying game build changes.
- **devkitPro/devkitA64 — RESOLVED 2026-06-04.** Baked into the `docker/` build image
  (`devkitpro/devkita64:20241023`, gcc 14.2). Base RomBase compiles end-to-end. *Pin caveat:* the
  image MUST stay on the `20241023` tag — `latest` (gcc 15) fails the fork's constexpr; don't bump blindly.
- **Telemetry feasibility (spread per-target) — RESOLVED 2026-06-05.** The deferred worry that
  `getCalcDamage` might not fire per-target for **spread doubles moves** is **empirically closed**: a
  Surf in a doubles battle produced **two DMG events** (one per opponent, `targetDmgRatio` 3072,
  `spreadHit` true), effectiveness correct, no crash. The hook→log→read-back loop (spike C6–C8) is done.
- **Telemetry event bugs (2026-06-05) — mostly RESOLVED + verified by the Tier-1 validator (0 dup-key,
  0 prio).** Fixed: TURN dup-key JSON (`BTL_POS_NULL` 0xFF→5), MOVE `prio` (now `GetPriority`), single-type
  dedup, HPSET dormancy (re-pointed to `HPMinus`), TERRAIN verified. **Remaining follow-ups:**
  (1) **WEATHER misses ability-set weather** — Tyranitar's Sand Stream set sand (TURN shows it) but no
  WEATHER event fired; `Section_ChangeWeather` doesn't catch ability-on-entry weather. Find that path.
  Move-set weather (Rain Dance) still unverified in-game.
  (2) **HPSET `cause` mis-maps** — `DamageCause`→name returns `UNK` on a move KO + spurious `LUNARDANCE`;
  fix the enum→name table.
  (3) `TERRAIN.left`=0 (duration not derived). (4) `pos`=`5` sentinel for ServerCommandExecutor-layer +
  benched mons — use `slot` as identity. None block coverage/positioning analysis.
- **Phase 1 debrief polish — FAINT cause + verdicts FIXED 2026-06-05 (pending re-verify).** Two root
  causes found for the "other" KO cause: (a) `BTL_POKEPARAM.GetDeadCause` is **unpopulated/garbage at
  `Section_CheckPokeDead` time** (returns OTHER or out-of-range junk — the 84/101/106 ids were this, NOT
  real `DamageCause` values; the enum is `uint8_t` and tops at `SICK_FUNJIN`=45); (b) a **wrong-ordinal
  `FaintCauseName`** (mapped 4→"move" but 4=recoil/`WAZA_KICKBACK`, `WAZA`=3). Fix: BattleLog now remembers
  the **last HPSET cause/attacker per mon** and FAINT falls back to it when GetDeadCause is unreliable;
  ordinal table corrected. Verdict phrasing tightened (thresholds + caps). **Longer-term option** if
  HPSET-fallback proves insufficient: enrich via `Section_CheckDeadAfterWazaDamage` @0x21AF090 (carries
  attacker + waza directly). **Player-facing UI — v1 spike doesn't render; v2 path known.** The debrief currently shows in the debug
  ImGui panel; the player-facing native-window v1 wrote text + called Unity `GameObject.SetActive`, which is
  NOT the game's reveal path → `msgState` stays Inactive, nothing renders. **v2 (documented in
  `codebase_docs/native-ui.md`):** `MsgWindow.OpenBtlMsgWindow(MsgWindowParam)` @0x1FADE10 (runs the real
  open state-machine) → `set_text` after open. In-battle window alive at finalize (timing-risky) vs field
  window (safe, needs scene-reload handoff). 4 in-game spike unknowns remain. Shipping also needs the display
  + hook moved outside `#if DEBUG_BUILD`.
- **HPSET dormancy — RESOLVED 2026-06-05.** Re-pointed from `putSimpleHp` (SimpleDamage/residual only,
  0 fires) to `ServerCommandExecutor.HPMinus` @0x1F1D640 (the all-HP-loss apply) — now fires on move
  damage with authoritative `hp.after`/`ko`. (Residual `cause`-mapping bug tracked above.)

## Resolved
- **Platform not chosen — RESOLVED 2026-06-04.** Spike retired the IL2CPP RE-difficulty risk;
  platform committed to **BDSP/Luminescent** (design-doc §8.2).
- **Stacked code modules — RESOLVED 2026-06-04.** Earlier worry was a separate BDSP_rombase
  module stacked on Luminescent's `exefs/subsdk1`. Resolved by building on the official
  **TeamLumi/Luminescent_ExLaunch** fork and adding telemetry hooks *alongside* theirs — one
  code module, supported path, no stacking. (Residual: still a modded binary → RVA re-derivation, above.)
- **RE target choice (vanilla vs modded) — SUPERSEDED.** Spike correctly ran on vanilla BD 1.3.0
  to isolate RE difficulty; the eventual build is on Lumi's patched `main`, folded into the
  RVA-re-derivation risk above.
- **Not-a-repo — RESOLVED 2026-06-04 (commit d894a17).** `git init` + hardened
  `.gitignore` done; game files/keys are gitignored. Doc `last_commit` stamps now track HEAD.
