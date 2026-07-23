# NPC Inventory — Littleroot, Route 101, Oldale

Dialogue-writing worksheet for the opening section. Generated 2026-07-22 against
commit `c8fcd701cc`. Companion to `.ii/specs/littleroot-intro-rewrite/plan.yaml`.

## How to use this

Write new dialogue against the **ID** column. Mind the **Role** column:

- **flavour** — rewrite freely, no mechanics attached.
- **text-only** — rewrite the strings, never the surrounding script commands. These
  NPCs set vars/flags, give items, or physically move the player.
- **global** — shared engine-wide. Rewriting changes every town in the game. Leave alone
  unless that is deliberate.

## The gender-duplication rule (read first)

Brendan's House and May's House are **the same two houses with roles swapped by player
gender**. `LittlerootTown_BrendansHouse_*` is the player's house if the player is male and
the rival's house if female; `MaysHouse_*` mirrors it. Both maps carry the same object list
and point at **shared** script labels (`PlayersHouse_*`, `RivalsHouse_*`), with hide-flags
deciding which set is visible.

So for house NPCs you write dialogue **once** and it covers both maps.

The exception is characters forked by `checkplayergender`, which need **two** versions —
a May line and a Brendan line. Those are marked `[2×]` below.

---

## Littleroot Town (outdoor)

| ID | Type | Position | Role | Currently says |
|---|---|---|---|---|
| `LITTLEROOT-TWIN-01` | Twin (little girl) | 16,10 | **text-only** | 4 branches by story state. Also physically shoves the player back off Route 101 before they have a Pokémon, and one branch sets `VAR_LITTLEROOT_TOWN_STATE=2`. Keep the branch structure. |
| `LITTLEROOT-FATMAN-02` | Fat Man | 12,13 | flavour | "If you use a PC you can store items and Pokémon." Hidden during the intro. |
| `LITTLEROOT-BOY-03` | Boy | 14,17 | flavour | "Prof. Birch spends days in his lab then suddenly goes out in the wild." |
| `LITTLEROOT-MOM-04` | Mom | 5,8 | **text-only** | Send-off scene. Sets `VAR_LITTLEROOT_TOWN_STATE=4`, removes herself. Text still mentions Running Shoes, which the box now gives — needs rewriting regardless. |
| `LITTLEROOT-RIVAL-05` | rival (dynamic sprite) | 13,10 | **text-only** | Post-Champion National Dex cutscene only. |
| `LITTLEROOT-BIRCH-06` | Prof. Birch | 14,10 | **text-only** | Post-Champion National Dex cutscene only. |

Signs: `LITTLEROOT-SIGN-A` town sign · `-B` lab sign · `-C` / `-D` the two house signs
(these two share one pair of strings, mirrored by gender). All flavour.

---

## Player's / Rival's House 1F  *(one set, both maps)*

| ID | Type | Role | Currently says |
|---|---|---|---|
| `PHOUSE1F-MOM-01` | Mom | **text-only** | The biggest dialogue surface in the section. Six-plus branches: heals your party, registers Match Call, gives the Amulet Coin, drives the intro states, runs the TV/Petalburg-broadcast scene. Rewrite line by line; do not collapse branches. |
| `PHOUSE1F-VIGOROTH1-02` | Vigoroth (mover) | flavour | Cry + one line. Present only during move-in. |
| `PHOUSE1F-VIGOROTH2-03` | Vigoroth carrying box | flavour | Same. |
| `RHOUSE1F-RIVALMOM-04` | Woman (rival's mother) | **text-only** | 4 branches + first-meet scene. Uses a son/daughter string buffer — keep the `{STR_VAR_}` or drop the `special` cleanly. |
| `RHOUSE1F-SIBLING-05` | Ninja Boy (rival's sibling) | flavour | "Do you have Pokémon?" Addresses you as big guy/big girl via a string buffer. |
| `PHOUSE1F-DAD-06` | Norman (Dad) | **text-only** | Only appears after the Petalburg badge. **Relevant to the new premise** — currently the only place Dad speaks at home. |
| `RHOUSE1F-RIVAL-07` `[2×]` | rival | **text-only** | 1F first-meeting cutscene. Sets `VAR_LITTLEROOT_RIVAL_STATE=3`. |

---

## Player's / Rival's Bedroom 2F  *(one set, both maps)*

| ID | Type | Role | Currently says |
|---|---|---|---|
| `RHOUSE2F-RIVAL-01` `[2×]` | rival | **text-only** | Idle chat branches are safe; the meet cutscene sets the town-exit gate. |
| `PHOUSE2F-MOM-02` | Mom | **text-only** | "How do you like your new room?" — spawned by the box cutscene. |
| `PHOUSE2F-BOX-A` | **moving box** (non-person) | **text-only** | **The intro gate in this hack.** Gives items, sets the clock silently, advances the intro state, clears the Vigoroths, spawns Mom. Text only — never the commands. |
| `PHOUSE2F-BALL-B` | Poké Ball (non-person) | **text-only** | Triggers the rival introduction. |
| `PHOUSE2F-PC-C` | PC | mixed | Own-house branch is the real PC UI. Only the rival's-PC e-mail text is rewritable. |
| `PHOUSE2F-CLOCK-D` | wall clock | flavour | "The clock is stopped." **Being deleted** per the design. |
| `PHOUSE2F-NOTEBOOK-E` | notebook | flavour | "Adventure Rule No. 1: open the menu." Obvious candidate to carry the career premise. |
| `PHOUSE2F-GAMECUBE-F` | GameCube | flavour | "It's a Nintendo GameCube." Obvious rewrite candidate. |

Décor (no dialogue): dolls, twelve Secret Base decoration slots. Ignore.

---

## Professor Birch's Lab

| ID | Type | Role | Currently says |
|---|---|---|---|
| `LAB-AIDE-01` | Scientist / aide | flavour | 3 branches about Birch being out doing fieldwork. |
| `LAB-BIRCH-02` | Prof. Birch | **text-only** | **The most mechanical NPC in the section.** Gives the Pokédex and Poké Balls, nicknames the starter, drives `VAR_BIRCH_LAB_STATE`, enables the National Dex. Under the new design this is also where the starter is chosen and where the career/Gym-circuit premise gets explained. |
| `LAB-RIVAL-03` `[2×]` | rival | flavour | Story-gated chat, every line gender-forked. |
| `LAB-BALL-CYNDAQUIL-04` / `-TOTODILE-05` / `-CHIKORITA-06` | Poké Balls | **text-only** | Post-game Johto starter gift. |

Signs: `LAB-MACHINE-A`, `LAB-BOOK-B`, `LAB-BOOKSHELF-C`, `LAB-PC-D` — all flavour, each
shared across several tiles so one rewrite covers all copies.

---

## Route 101

| ID | Type | Position | Role | Currently says |
|---|---|---|---|---|
| `R101-YOUNGSTER-01` | Youngster | 16,8 | flavour | "Take tired Pokémon to the Center in Oldale." |
| `R101-BIRCH-02` | Prof. Birch (chased) | 9,13 | **being deleted** | The rescue cutscene. |
| `R101-ZIGZAGOON-03` | Zigzagoon | 10,13 | **being deleted** | Cutscene actor. |
| `R101-BAG-04` | Birch's bag | 7,14 | **being deleted** | Currently the starter-choice gate; its flag-setting must be reproduced in the lab. |
| `R101-BIRCH-RATE-05` | Prof. Birch (roaming) | 5,11 | **global** | Pokédex rating / Match Call. Shared across several routes. |
| `R101-BOY-06` | Boy | 2,13 | flavour | "Wild Pokémon jump out in tall grass." Appears only after the lab visit. |

Sign: `R101-SIGN-A` — "Route 101 ↑ Oldale Town". Flavour.

---

## Oldale Town (outdoor)

| ID | Type | Position | Role | Currently says |
|---|---|---|---|---|
| `OLDALE-GIRL-01` | Girl | 16,11 | flavour | "I'm saving my progress." |
| `OLDALE-MARTEMP-02` | Mart clerk (outdoors) | 13,7 → 13,14 | **text-only** | Walks you to the Mart, gives a free Potion. Repositioned by story state. |
| `OLDALE-FOOTPRINTS-03` | Maniac | 8,9 → 1,11 | **text-only** | **The Route 102 roadblock.** Shoves you back until `FLAG_ADVENTURE_STARTED`. |
| `OLDALE-RIVAL-04` `[2×]` | rival | 11,19 | **text-only** | Post-Route-103 departure. **This is where the rival separates from you under the new design.** |

Signs: `OLDALE-SIGN-A` town sign (flavour) · Center and Mart signs are **global**.

---

## Oldale interiors

| ID | Type | Map | Role | Currently says |
|---|---|---|---|---|
| `OLDALE-H1-WOMAN-01` | Woman | House 1 | flavour | Party-order tutorial. |
| `OLDALE-H2-WOMAN-01` | PokéFan (f) | House 2 | flavour | "Pokémon level up when they battle." |
| `OLDALE-H2-MAN-02` | School Kid (m) | House 2 | flavour | "You'll go further with strong Pokémon." |
| `OLDALE-MART-CLERK-01` | Clerk | Mart | **global** | Shop UI; greeting strings are engine-wide. |
| `OLDALE-MART-WOMAN-02` | Woman | Mart | flavour | 2 branches explaining why Poké Balls are out of stock. Write both. |
| `OLDALE-MART-BOY-03` | Boy | Mart | flavour | Potion / fainting tutorial. |
| `OLDALE-PC1F-NURSE-01` | Nurse | Center 1F | **global** | Healing dialogue, every Center in the game. |
| `OLDALE-PC1F-GENT-02` | Gentleman | Center 1F | flavour | "Trainers can use the PC." |
| `OLDALE-PC1F-BOY-03` | Boy | Center 1F | flavour | "Pokémon Centers are great." |
| `OLDALE-PC1F-GIRL-04` | Girl | Center 1F | flavour | 2 branches on having the Pokédex. Write both. |
| `OLDALE-PC2F-*` (4 NPCs) | Attendants, Mystery Gift | Center 2F | **global** | Union Room / Wireless / Direct Corner. Skip. |

---

## Text file map

| Label prefix | File |
|---|---|
| `LittlerootTown_Text_*` | `data/maps/LittlerootTown/scripts.inc` |
| `PlayersHouse_1F_Text_*` | `data/maps/LittlerootTown_BrendansHouse_1F/scripts.inc` |
| `PlayersHouse_2F_Text_*` | `data/maps/LittlerootTown_BrendansHouse_2F/scripts.inc` |
| `RivalsHouse_1F_Text_*` | `data/maps/LittlerootTown_MaysHouse_1F/scripts.inc` |
| `RivalsHouse_2F_Text_*` | `data/maps/LittlerootTown_MaysHouse_2F/scripts.inc` |
| `LittlerootTown_ProfessorBirchsLab_Text_*` | `data/maps/LittlerootTown_ProfessorBirchsLab/scripts.inc` |
| `Route101_Text_*` | `data/maps/Route101/scripts.inc` |
| `OldaleTown_Text_*` | `data/maps/OldaleTown/scripts.inc` |
| `OldaleTown_{House1,House2,Mart,PokemonCenter_1F}_Text_*` | the respective map's `scripts.inc` |
| shared control flow (Mom, Vigoroth, box, clock) | `data/scripts/players_house.inc` — logic only, no strings |
| `gText_*` | `src/strings.c` / `data/text/` — **global** |

## Counts

23 freely-rewritable flavour NPCs and signs · 16 text-only (mechanics attached) ·
7 global (leave alone) · 3 being deleted with the Birch rescue.
