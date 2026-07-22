---
last_updated: 2026-06-05T00:00:00Z
last_commit: 63a5474
---

# Team Builder item (#9) — design spec (Phase 2, not yet built)

A special key item that opens a **team build-and-evaluate** tool. Strand B's centerpiece (teaching team
prep) and the **static / pre-battle complement** to the dynamic post-battle evaluator (#1). Status: design
spec — no code yet. Build after Phase 1 (post-battle feedback loop).

## The symmetry that makes this cheap: one per-mon record, two consumers
The telemetry **`START` event already emits exactly the per-mon record the Team Builder needs** —
`{slot, dex, name, types[], abil, item, lv, stats{hp,atk,def,spa,spd,spe}, moves[{id,name,type,cat}]}`.
So the Team Builder reads the *same shape* (the player's party at build time) that the evaluator reads
from a battle log. **Build ONE team-analysis engine** consumed by both #1 (battle debrief) and #9
(builder). The host-side `tools/telemetry_analyzer/` already encodes the type chart + coverage/role math —
that logic is the prototype for the in-mod engine.

## Scope A — per-mon synergy eval (moveset × stats × ability)
Computable, mostly objective:
- **Offensive identity mismatch:** attack stat vs damaging-move categories — e.g. high Atk mon carrying
  mostly Special moves (or vice-versa); flag the wasted stat.
- **STAB presence:** does it carry a damaging move of its own type(s)?
- **Coverage within the set:** distinct attacking types; redundant same-type moves; what it can't touch.
- **Ability utilization:** does the set/role pay off the ability? (weather/terrain-setter ability with no
  abuser support; speed ability unused; etc.) — heuristic, flag low-confidence.
- **Stat-spread ↔ role coherence:** fast+frail → offense; bulky+slow → wall / Trick Room; mixed → flag.
- **Item synergy** (when items modeled): item matches the role (Life Orb on attacker, Leftovers on wall).

## Scope B — team-level eval
- **Offensive coverage:** union of attacking types the team hits super-effectively; **gaps** (types nothing
  on the team dents).
- **Defensive profile:** shared/stacked weaknesses, **4× weaknesses**, types **nothing on the team resists**.
- **Speed picture:** speed tiers; presence of **speed control** (Trick Room / Tailwind / paralysis / drops)
  — ties to Gym 5.
- **Role balance:** count of attackers / support / setup / walls / pivots; over-reliance on one mon or type.
- **Risks / threats surfaced ("de-risks"):** common threat archetypes the team has no answer to; single
  points of failure (one mon covering a whole role).

## Curriculum tie-in
Mirrors the diagnostic dimensions of #1 (coverage, environment, positioning) and the **Gym 8 (Team
Building)** concepts: roles & win-conditions, cores & synergy, type coverage, EV/damage-calc, movesets.
The Builder is where the player practices what Gym 8 teaches; its feedback uses the same vocabulary as
the leader debrief.

## Open sub-decisions (need user input before build)
1. **UI surface** — (a) reuse a fast ImGui-style overlay like the dev menu (quick to build, dev-flavored)
   vs (b) a proper player-facing native menu (polished, much larger build, real UI work). The dev-menu
   ImGui is `#if DEBUG_BUILD` only, so a shipped player tool likely needs (b) or a release-safe ImGui path.
2. **Availability** — key item from early game (always usable) vs unlocked / gym-gated.
3. **Where analysis runs** — in-mod C++ engine vs port the Python analyzer's logic to C++ (shared with #1).
4. **Data entry** — does the Builder let you assemble a *hypothetical* team (pick any species/moves) or only
   evaluate the player's *current* party? (Hypothetical = more teaching value, more UI.)

## Sequencing
After Phase 1 (post-battle feedback). Reuses the #1 analysis engine + type chart. The per-mon record is
already produced by `START` — no new telemetry needed; the Builder just needs party-read + the engine + UI.
