# Vision

**Pokémon Erudite Diamond & Eloquent Pearl** — an educational Pokémon ROM hack that teaches
VGC-style competitive **doubles** play, using the **gym challenge as the curriculum**.

- Each gym = a lesson. Elite 4 = capstone exam. Postgame = world-champion ladder.
- Two parallel strands: **battle execution** (gym arc) + **team preparation/raising**
  (player raises own team, taught continuously via NPC tutors).
- Singles foundation Gyms 1–3 → doubles Gyms 4–8. Each doubles gym extends a singles
  fundamental into the format (targeting extends damage, speed-control extends tempo, etc.).

## Roster pillar — the wild gives you only base forms

The wild only spawns the **lowest evolution stage** (baby form if one exists), so every
competitive Pokémon must be **raised and evolved by the player** — the roster rule *is* the
team-raising lesson (Strand B). National Dex, geographically gated (later map areas host later
regions). Lore: Pokémon are born in their baby form and evolve only through strong bonds with
trainers and challenges they'd never face in the wild — friendship evolutions encode this
directly. Legendaries/mythicals are static encounters; trade evolutions happen via special
story NPCs. Details in `planned-features.md` #7–#8.

## The centerpiece

A **post-battle diagnostic evaluator**. Battle events are logged during the fight; *after*
the fight an analyzer computes aggregate diagnostics and maps patterns to thematic verdicts.

- **Diagnostic, not move-by-move** — surfaces patterns/gaps, never specific turns or moves.
- Three dimensions: **environment management**, **team coverage**, **positioning/sequencing**.
- Practice fights → one concept's advice. Leader fights → full debrief + grade (decoupled
  from win/loss). No mid-battle injection.

This evaluator needs **rich battle telemetry**, which drove the platform decision.

## Platform — DECIDED: BDSP / Luminescent

The BDSP de-risking spike retired the IL2CPP RE-difficulty risk (a hookable battle function
exposing `{move type, damage, target}` was located in minutes). Platform is resolved:

- **Base:** build on **Luminescent Platinum** (BDSP romhack, Gen 8 mechanics) via the
  open-source **TeamLumi/Luminescent_ExLaunch** fork (officially supported code path) +
  TeamLumi Gamedata + PKHeX branch for data. BSD-3-Clause (credit + license + note mods).
- **Mechanics era:** inherited Gen 8 + Fairy, **no Tera/Mega** (Luminescent avoids gimmicks).
- **Telemetry:** C++ hooks in ExLaunch, added *alongside* TeamLumi's (not a separate stacked
  module). Damage/coverage hook spike-validated; environment + positioning hooks still to locate.
- **Dev env:** Mac, but ExLaunch builds only on **Linux/WSL** → Docker/VM on the Mac.

Remaining go/no-go before scaling: one empirical readback in a **doubles battle with a spread
move**. Decomp candidates (pokeemerald-expansion, pokeplatinum) retained only for the record.

_Full requirements: `docs/design-doc.md`._
