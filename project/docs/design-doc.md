# Pokémon Erudite Diamond & Eloquent Pearl — Design Doc

*A VGC-doubles teaching ROM hack · Status: requirements draft v0.1*

A status tag is on each item:
- **[CONFIRMED]** — you've decided this
- **[PROPOSED]** — my suggestion, awaiting your call
- **[OPEN]** — needs a decision before it can be specced

---

## 1. Concept

An **educational Pokémon ROM hack** that teaches **VGC-style competitive doubles** play, using the **gym challenge as the curriculum**. Each gym is a lesson; the Elite 4 is the capstone exam; the postgame is a world-champion ladder. **[CONFIRMED]**

- **Base:** **Pokémon Luminescent Platinum** (BDSP romhack, Gen 8 mechanics). Build on **TeamLumi/Luminescent_ExLaunch** (their fork of Martmists's BDSP rombase) for code; TeamLumi Gamedata + PKHeX branch for data. BSD-3-Clause — credit + license + note modifications required. **[CONFIRMED]**
- **Dev platform:** Mac, but ExLaunch builds only on **Linux/WSL** → use a Linux VM or Docker container on the Mac. Toolchain: CMake + devkitPro + Keystone-Engine; Ghidra (Switch Loader) + Il2CppDumper for RE. **[CONFIRMED]**

---

## 2. Curriculum strands

The game teaches along **two parallel strands**, because real VGC is roughly half in-battle execution and half team preparation. **[CONFIRMED]**

- **Strand A — Battle execution:** delivered through the gym arc (below).
- **Strand B — Team preparation / raising:** the player **raises their own team** (catch, level, evolve, move/item/ability choices, EV/IV/nature management). Raising is a core loop, taught continuously via NPC tutors rather than a single gym, since the player needs a viable team from Gym 1 onward.

---

## 3. Gym syllabus

Singles foundation in **Gyms 1–3** (transfers directly to doubles); doubles from **Gym 4** onward. Each gym teaches its theme **comprehensively** — roughly 4 concepts, one per non-leader trainer, with the trainer count scaling to the concepts. **Coverage over count: the goal is to teach everything.** The synthesis gym (8) runs denser. **[CONFIRMED structure]**

| Gym | Format | Theme | Concepts (one per trainer) |
|-----|--------|-------|----------------------------|
| 1 | Singles | Fundamentals of Damage | Type matchups · STAB & dual typing · Physical/Special split · Move properties (coverage, accuracy, secondary effects) |
| 2 | Singles | Tempo & Stats | Reading stats & base stats · Speed tiers / outspeeding · Priority brackets · Stat stages (setup, drops, Intimidate) |
| 3 | Singles | Attrition & Positioning | Status conditions · Entry hazards & removal · Residual damage & recovery · Switching & momentum |
| 4 | Doubles | Welcome to Doubles | Targeting & 4-mon turn order · Spread moves (reduction + friendly fire) · Protect/Detect tempo · Focus fire & Fake Out |
| 5 | Doubles | Speed Control | Trick Room · Tailwind · Speed-drop control (Icy Wind/Electroweb) · Paralysis & playing around TR |
| 6 | Doubles | Weather & Field | Weather setting (abilities + moves) · Weather abusers · Weather-boosted moves & chip · Weather wars |
| 7 | Doubles | Support & Disruption | Redirection (Follow Me/Rage Powder) · Disruption (Taunt/Encore) · Enabling support (Helping Hand/screens) · Defensive support (Intimidate/protection/healing) |
| 8 | Doubles | Team Building | Roles & win conditions · Cores & synergy · Type coverage (offense + defense) · EV spreads & damage calc · Movesets, items, IVs & natures |
| E4 | Doubles | Capstone | Integration across the whole team; opponents punish misplays |
| Postgame | Doubles | World Champion ladder | Battle Frontier–style escalating ladder |

**Why this order:** singles first builds a complete trainer on universal fundamentals, then each doubles gym extends a singles fundamental into the format:
- **G4** (targeting/spread) extends **G1** (damage/type) to two targets.
- **G5** (speed control) extends **G2** (tempo/priority/speed) to team-wide manipulation.
- **G6–G7** (weather, support/disruption) extend **G3** (status/hazards/positioning) into doubles field control.
- **G8** synthesizes everything into a self-built team.

*Mechanics-era note: weather and hazards are Gen 4–native, so they hold under either era. Terrain and modern support tools exist only under the modern-backport option (§8).*

---

## 4. In-gym structure (per gym)

Each gym is a "classroom" with a guided-practice → graded-exam arc. **[CONFIRMED]**

**Practice battles (non-leader gym trainers):**
- A gym's concepts are **split across its trainers** — one trainer per concept (so trainer count = concept count).
- Each trainer's **fixed team is built to surface that trainer's concept.**
- Player uses the fixed team; **not graded.**
- After the battle, the trainer gives **advice on their specific concept**, based on how the player handled it.

**Gym leader battle:**
- Player uses their **own raised team**.
- **Post-battle debrief** — the leader reviews the fight and the player's calls (optionally a replay-style walk-through of key turns). *No mid-battle interruption.*
- **A separate grade**, decoupled from win/loss, evaluating **all of the gym's concepts together**.

---

## 5. Feedback model

**All feedback is post-battle** — surfaced by one evaluator that reads a battle log after the fight. **No mid-battle injection.**

| Output | Where | Depth |
|--------|-------|-------|
| Concept advice | Practice fights | One concept, based on how the player handled it |
| Debrief + grade | Leader fight | All concepts; full review + grade, decoupled from win/loss |

Feedback granularity is **diagnostic, not move-by-move** — it surfaces patterns and gaps, never specific turns or moves. Three diagnostic dimensions:
- **Environment management** — weather/terrain value and contest.
- **Team coverage** — per-type damage taken (defensive gaps) + offensive answers carried/used (move typings).
- **Positioning / sequencing** — unfavorable matchups left in, unused bench answers, lead choice.

Each gym leader's debrief emphasizes the dimensions tied to that gym's concepts (environment ↔ G6, coverage ↔ G1 & G8, positioning ↔ G3–G4).

---

## 6. Curriculum delivery mechanics **[CONFIRMED]**

- NPC lesson dialogue.
- Forced practice battles with fixed teams (in-gym).
- Post-battle concept advice (practice) and post-battle debrief + grade (leader).
- **Deferred:** standalone loaner/sandbox drill teams (revisit later).

---

## 7. Technical build breakdown

**Centerpiece — post-battle analysis layer.** During battle, **event logging** records a moderately rich log: moves used and their types, per-type damage dealt/taken, switches and their timing, field/weather state, KOs, and the player's bench. *After* the battle, an analyzer computes aggregate **diagnostics** (environment value differential, defensive/offensive coverage gaps, matchup-quality-over-time, bench utilization) and maps patterns to thematic verdicts — never per-turn. Practice fights surface one concept's diagnostic; leader fights surface all of the gym's. Still post-battle — **no real-time hooks or UI injection**.

*Telemetry note: implemented as C++ hooks in ExLaunch (Luminescent's exefs code base). The damage/coverage hook is spike-validated — `getCalcDamage` (§10). Environment and positioning need their own hooks (field-state accessor; switch/party reads), same technique, not yet located.*

*Removed: mid-battle dialogue injection / live callouts.*

**Fixed-team practice battles.** Implement a temporary-party swap via ExLaunch (set the fixed team for the battle, restore the player's team after). BDSP's Battle Tower party-set logic is a reference point; likely a custom hook rather than a clean reusable facility.

**Postgame ladder.** Reuse/extend BDSP's existing **Battle Tower** as the world-champion ladder. Low-risk.

**Team-prep QoL — mostly free.** BDSP/Gen 8 already has Destiny Knot, Hyper Training/Bottle Caps, Mints, and modern EV training natively (and Luminescent layers its own QoL), so the punishing-grind problem largely doesn't arise — no backport needed, unlike the decomp paths.

**Standard content work.** Gym maps & scripts, NPC tutors, trainer/team data, all lesson, advice, and debrief text.

---

## 8. Open decisions (need your input)

1. **Mechanics era. [RESOLVED — inherited]** Building on Luminescent = **Gen 8 mechanics + Fairy, no Tera/Mega** (Luminescent explicitly avoids gimmicks). "Modern VGC" here means Gen-8-era. Adding Tera would be original work against the base's grain — out of scope unless deliberately chosen later.

2. **Platform / base. [RESOLVED — BDSP (qualified), pending readback]** The BDSP spike (§10) located a hookable battle function exposing all needed data in minutes, retiring the IL2CPP RE-difficulty risk. Platform = **BDSP, Luminescent base**, pending the empirical readback gate (§10). Decomp candidates retained for the record:
   - *Gen 3 decomp — pokeemerald-expansion:* native Mac build, readable C battle engine (easy to instrument), Gen IX mechanics built in, richest "build on existing" ecosystem. (Was the decomp front-runner.) Cost: oldest cartridge.
   - *Gen 4 decomp — pokeplatinum:* Sinnoh, readable engine too, but Wine toolchain + thin ecosystem.
   - *BDSP / Luminescent (non-decomp, Switch):* later gen + 3D + build on Luminescent, but the diagnostic telemetry now requires instrumenting the Unity/IL2CPP battle engine (hard), plus Windows toolchain on Mac.

3. **Evaluation granularity. [RESOLVED — middle/diagnostic]** No move/turn references; thematic diagnostics across environment, coverage, and positioning (see §5). Consequence: needs rich battle telemetry → favors a readable decomp engine (§8.2).

4. **Roster scope. [OPEN]** Which Pokémon are available and when (regional dex only vs. expanded National Dex)?

5. **Working title. [RESOLVED]** *Pokémon Erudite Diamond & Eloquent Pearl.*

*Resolved this round: evaluation is **post-battle only** (no mid-battle callouts).*
*Resolved earlier: battle format (singles G1–3 → doubles G4–8), hazards (core in G3), middle-gym arrangement (§3, pending sign-off).*

---

## 9. Decision log

- Switched base from BDSP/Luminescent Platinum (Switch, Windows toolchain) to pret/pokeplatinum (Gen 4, Mac-buildable).
- Players raise their own team; pre-built handed teams dropped.
- Fixed teams confined to in-gym practice battles; loaner/sandbox drills deferred.
- Practice = post-battle advice only; grading + live callouts reserved for leaders.
- Singles foundation = Gyms 1–3; doubles = Gyms 4–8 (singles knowledge transfers).
- Hazards integrated into Gym 3 (singles attrition), not a separate side path.
- Each gym = 3 concepts, one per trainer; per-trainer fixed teams + concept-specific post-battle advice.
- Gym concepts re-arranged into a scaffolded singles→doubles spread (each doubles gym extends a singles fundamental).
- Dropped "bring 4 of 6" / team preview — standard full-team format throughout (also removes a from-scratch UI/engine build, since Gen 4 has no native team preview).
- No fixed concepts-per-gym rule; expanded to comprehensive coverage (~4 per gym, more for synthesis). Trainer count scales with concepts. Principle: teach everything.
- Evaluation is **post-battle only** — dropped mid-battle live callouts. Becomes battle-event logging + a post-battle evaluator/debrief (much lighter). Reopened the platform/base question as a result.
- Evaluation granularity set to **middle/diagnostic** — thematic feedback on environment, team coverage, and positioning; no move/turn references. This needs rich battle telemetry, which re-tilts the platform toward a readable decomp engine (pokeemerald-expansion front-runner).
- Decided to run a **BDSP-only difficulty spike** before committing a platform (§10); decomp control dropped from the MVP for now.
- BDSP spike → **QUALIFIED PASS**: hookable damage function (`getCalcDamage`, w/ target/move/type/out-damage) found in minutes; RE-difficulty risk retired. **Platform resolved to BDSP** (Luminescent base), pending one doubles-spread readback as the go/no-go before scaling.
- Title chosen: **Pokémon Erudite Diamond & Eloquent Pearl**.
- Base confirmed: **build on Luminescent Platinum** via the open-source TeamLumi/Luminescent_ExLaunch fork (officially supported path); add telemetry hooks alongside theirs (don't duplicate hooks). Mechanics inherited = Gen 8 + Fairy, no Tera. Build env = Linux/WSL (Docker/VM on Mac).

---

## 10. MVP / de-risking spike (next action)

**Decision:** before committing a platform, run a **BDSP-only** difficulty spike. (Decomp control dropped for now.)

**The one question:** can a BDSP battle function be hooked to capture structured battle data (`{move type, damage, target}`) into a log readable after the fight?

**Scope:** one hooked battle function, one logged tuple, one battle, read back via BDSP_rombase's built-in logging. **No** diagnostics, UI, or curriculum.

**Decision rule (time-box ~1 weekend):**
- ✅ Found + hooked + correct data → telemetry layer is just "more hooks of the same kind"; BDSP viable, later-gen alive.
- ⚠️ Doable but slow → viable; budget accordingly.
- ❌ Couldn't locate/hook one battle function in the box → go decomp (same data = one line in readable C).

**Key findings shaping the spike:**
- The toolchain is **mostly Mac-capable** (Ghidra, hactool, devkitPro, CMake, .NET for Il2CppDumper). The real difficulty is the **IL2CPP reverse-engineering**, not the OS.
- **BDSP_rombase already provides logging** (Wi-Fi / in-game debug UI), so the spike doesn't build its own.
- Hardest sub-step = locating a usable battle function in the `Pml` namespace (step 4 of the runbook).

Full agent-executable steps: see the separate **BDSP spike setup runbook**.

### Spike result — run 1: QUALIFIED PASS

- **Found:** `Section_CalcDamage.getCalcDamage(attacker, defender, WazaParam, TypeAffinity.AffinityID, targetDmgRatio, isCritical, isMigawariExist, out ushort damage)` @ RVA `0x21ADDC0` — one signature exposing target, move, type, and out-damage, with a real RVA (has a body → hookable), plus 3 backup targets. Located in ~minutes from dumped symbols. **The "real difficulty" (step 4 / IL2CPP RE on Mac) is retired.**
- **Held (not yet run):** the empirical readback (hook → log → read back).
- **Go/no-go gate before scaling:** one readback **in a doubles battle with a spread move** — confirms live path + arg-marshalling + multi-target behavior at once. (`targetDmgRatio` in the signature suggests it already handles the spread modifier; verify.)
- **Still to locate (same technique, not yet verified):** `getCalcDamage` serves the **coverage** diagnostic only. Environment diagnostic needs a **field/weather-state** hook; positioning diagnostic needs **switch/party** hooks.
- **Plumbing caveat:** `out damage` is empty at entry → use a wrap/post-hook to read it; mind AArch64 arg marshalling for the struct/enum/instance args.