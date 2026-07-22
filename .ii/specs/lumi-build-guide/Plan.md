# Building Your Own ROM Hack on Luminescent Platinum — Definitive Guide (from TeamLumi's own docs)

> Distilled from TeamLumi's authoritative sources (cloned read-only into `spike/work/lumi-docs/`):
> - **`TeamLumi/luminescent-team`** — the website source for luminescent.team (Docusaurus). The rom-hacking guide lives under `rom-hacking/` and end-user install under `docs/installation/`.
> - **`TeamLumi/Luminescent_ExLaunch`** — the exefs (C++ injection) mod base. Local clone at `build/Luminescent_ExLaunch/`.
> - **`TeamLumi/Gamedata`** — the editable game-data (JSON) + Python tooling that feeds the romfs masterdatas.
>
> Citations below are `repo:path` relative to those clones. Where a fact is ours/inferred (not stated by TeamLumi), it is flagged **[GAP]**.

---

## 0. Mental model: what "Luminescent" actually is

Luminescent Platinum (internal codename **"Re:Lumi"**) is a ROM hack of **Pokémon Brilliant Diamond / Shining Pearl, update 1.3.0** — NOT base/launch BDSP. It is delivered as two layered pieces on top of the retail game:

- **exefs** — compiled C++ code injected into the game's executable (IL2CPP `main`). Built from **Luminescent_ExLaunch**.
- **romfs** — replacement/added data files (the "masterdatas", message tables, scriptable objects, encounter tables, etc.). Sourced from **Gamedata** + the Unity asset pipeline.

> "There are a few main components to exefs modding… The basic format is to use ghidra to find an offset where we want to inject custom code. We then write C++ code and build it using ExLaunch. This then gives us ExeFS files we can install on our switch or emulator."
> — `luminescent-team:rom-hacking/exefs/guide.md`

Your own hack = **a fork of `Luminescent_ExLaunch`** (your exefs/code) **+ a Luminescent romfs** (data; edited via Gamedata if you change data). You do not fork "Luminescent" as a single thing — there is no monorepo. (See §2.)

---

## 1. End-to-end "build your own romhack on Luminescent" workflow

This is the canonical sequence TeamLumi documents (combining `rom-hacking/exefs/exlaunch.md`, `…/guide.md`, and the install docs):

1. **Own a legit BD/SP 1.3.0** (game + the 1.3.0 update; not 1.1.3, not launch). Set it up in your emulator/console. — `luminescent-team:docs/installation/ryujinx.mdx` step 1; `…/atmosphere.mdx` step 1.
2. **Set up the build environment** (`luminescent-team:rom-hacking/exefs/exlaunch.md`):
   - WSL/WSL2 + a Linux distro (Ubuntu recommended). Building is "only tested with Linux and WSL".
   - **devkitPro** pacman + `switch-dev` + `switch-portlibs`.
   - **Python** + the **keystone-engine** pip module.
   - Latest **CMake** (Kitware APT).
   - **Ghidra** (or IDA) for finding offsets — `…/exefs/ghidra.md`.
3. **Clone the base** — start your hack from the Luminescent fork (NOT plain BDSP_rombase, if you want all of Lumi's features/backend):
   > `git clone https://github.com/TeamLumi/Luminescent_ExLaunch.git`
   > — `luminescent-team:rom-hacking/exefs/exlaunch.md` step 7. (`Martmists-GH/BDSP_rombase` is the upstream base; Lumi_ExLaunch is the fork to build on.)
4. **Write your feature** (`luminescent-team:rom-hacking/exefs/guide.md` "Example Usage"):
   - Use Ghidra to find the target function's **offset** in `main`.
   - Declare the feature in `src/mod/features/features.h` (prefix `exl_`, suffix `_main`), and call it from `exl_feature_main()` in `src/mod/features/main.cpp`.
   - Create `src/mod/features/<name>.cpp`, `#include "exlaunch.hpp"`, define a hook (`HOOK_DEFINE_REPLACE` / `_TRAMPOLINE` / `_INLINE` — see `…/exefs/hooks.md`), and `InstallAtOffset(0x…)`.
   - For internal types/functions, add headers under `src/mod/externals/` using `ILClass`/`ILStruct` + `external<T>()` (`…/exefs/headers.md`).
5. **Build the exefs** (`luminescent-team:rom-hacking/exefs/guide.md` "Building"):
   ```bash
   cmake -G "Unix Makefiles" -DCMAKE_BUILD_TYPE=Debug \
     -DCMAKE_INSTALL_PREFIX=out/install/WSL-GCC-Debug \
     -DCMAKE_TOOLCHAIN_FILE=cmake/toolchain.cmake -Bbuild
   cd build
   make RomBase_release_<target>     # target ∈ {atmosphere, ryujinx, yuzu, modmanager}
   make RomBase_zip_<target>         # optional zip
   make RomBase_ftp_<target>         # optional FTP push (atmosphere/modmanager only)
   ```
   > "The two actual files that get built (main.npdm and subsdk9) are **the same** no matter which of the targets you build" — only the output folder layout differs. (`…/guide.md`)
6. **Get/refresh the romfs** matching your data (see §4). If you only changed code, reuse the existing Luminescent romfs for your paired version. If you changed data, regenerate via Gamedata + the Unity pipeline.
7. **Assemble + deploy** the `exefs` + `romfs` (and the `.ips`) into your emulator/CFW layout (see §5).
8. **Verify the "good install" checks** (see §6) and test.

---

## 2. Which repos you use and how they fit

| Repo | Role | You fork/clone? |
|---|---|---|
| **`Luminescent_ExLaunch`** | The **exefs** side: C++ injection mod base. Produces `main.npdm` + `subsdk9`. | **Yes — fork/clone this; it is the root of your project.** `build/Luminescent_ExLaunch/` is our fork (a git submodule per repo `.gitignore`). |
| **`Gamedata`** | The **romfs/data** side: editable JSON (`PersonalTable`, `WazaTable`, encounter/message/scriptable tables…) + Python tasks that read/produce those JSON. Feeds the masterdatas under `romfs/Data/StreamingAssets/AssetAssistant/…`. | Clone/fork **only if you edit data**. |
| **`Martmists-GH/BDSP_rombase`** | Upstream of ExLaunch (Sigma Platinum base). | No — Lumi_ExLaunch is the fork of it. |
| **`TalonSabre/LumiHeX`** | Custom **PKHeX** branch for editing Luminescent saves. | Tooling only. `luminescent-team:docs/faq.md` ("Does PkHax work… we have to use a custom branch"). |

**Relationship:** ExLaunch (code → exefs) and the romfs (data) are **two independent layers** stacked on retail BD/SP 1.3.0. Your mod is **a fork of ExLaunch**; data changes are layered via **a separate romfs built from Gamedata** (+ Unity). They are NOT one repo and the build does not produce the romfs (confirmed: ExLaunch's CMake only emits `main.npdm` + `subsdk9` — see §5).

- ExLaunch module config: `build/Luminescent_ExLaunch/config.cmake` (`add_module(9 RomBase …)`, variants `Diamond`=`0100000011D90000`, `Pearl`=`010018E011D92000`).
- Gamedata romfs paths (where the data lands): `Gamedata/Python_tasks/load_files.py` comments — e.g. `romfs/Data/StreamingAssets/AssetAssistant/Pml/personal_masterdatas`, `…/Message/{english,common_msbt}`, `…/Dpr/scriptableobjects/gamesettings`.

---

## 3. Versioning / pairing rule

**TeamLumi pairs ExLaunch builds to Luminescent ("Re:Lumi") game releases explicitly, by release naming — there is no separate published "pairing table".** The pairing is: **each ExLaunch tag's release IS the exefs build for a specific Re:Lumi version.**

Evidence (GitHub releases on `TeamLumi/Luminescent_ExLaunch`, via `gh release view`):
- Tag **`1.0.20a`** → release title *"ExeFS Build for 1.0.20 Alpha of Re:Lumi."*, single asset `exefs_1.0.20a.zip`.
- Tag **`1.0.15a`** → release title *"ExeFS Build for 1.0.15 Alpha of Re:Lumi."*, single asset `exefs_1.0.15a.zip`. (Introduced the **JSON save rework** — "breaks save file compatibility with any previous version.")

So the rule is: **the exefs (ExLaunch tag) and the romfs (Re:Lumi/Gamedata version) ship together and must be matched.** The binding mechanism is **offsets**: every hook/external in ExLaunch is hard-coded to an offset in a *specific* game's IL2CPP `main`. If the romfs/`main` you run against does not match the build the offsets were derived from, hooks land on the wrong code → crashes/bad behavior.

- Offsets are version-specific: `InstallAtOffset(0x020349e0)` etc. in `…/exefs/guide.md`; `external<T>(0x…)` in `…/exefs/headers.md`.
- Save format is also versioned at the ExLaunch layer (JSON save rework at 1.0.15a) — another reason code+data must move together.

**On our specific "2.2F ≈ ExLaunch 1.0.15a" question:** the guide does **not** publish an explicit "2.2F ⇔ 1.0.15a" mapping. The authoritative method is *not* a lookup table — it is **"use the `exefs_<ver>.zip` that the Re:Lumi release of that version shipped, against that same release's romfs."** **[GAP]** To pin an exact code↔data version for *our* fork, match the ExLaunch **tag** to the Re:Lumi release we extracted the romfs from (i.e. dump the romfs and the exefs from the *same* Nexus release), rather than mixing a newer code tag with older data (which is exactly our 1.0.20a-code-vs-2.2F-data bug).

---

## 4. romfs — prebuilt asset or built from Gamedata?

**The shipped romfs is a release/asset deliverable, NOT produced by the ExLaunch build and NOT directly produced by the Gamedata repo's CI.** How it is obtained/built:

- **For most developers:** the romfs comes **with the Luminescent release** (the Nexus mod download is a `Luminescent/` folder containing both `exefs` and `romfs`). — `luminescent-team:docs/installation/ryujinx.mdx` step 5 ("…'Luminescent' that contains the exefs and romfs"); `…/atmosphere.mdx` step 4.
- **The Gamedata repo is the *source* for data, not a one-button romfs builder.** Its `README.md` "Gather the data (Relumi)" pipeline is:
  1. Pull latest **Romhack_Unity**; delete existing AssetBundles; **run the Build command in Unity**;
  2. **Unpack** `common_msbt`, `english`, `gamesettings`, `masterdatas`, `personal_masterdatas`;
  3. Update the JSON files in Gamedata (per `load_files`); copy TMLearnset JSONs.
  So the **romfs masterdatas are produced by the Unity project (Romhack_Unity) building AssetBundles**, with Gamedata holding the editable JSON that those bundles/tools consume. **Tools involved:** Unity (Romhack_Unity, AssetBundle build/unpack), Gamedata's `Python_tasks/*.py` (e.g. `load_files.py`, `pokedex_generator.py`, `convert_lmpt_data.py`, `trainerDocsUtils.py`), and a PokeAPI helper (`pokeapi_access.py`, needs `python 3.11.4` + `pokebase`).
- Gamedata's GitHub Action (`Gamedata:action.yml` + `entrypoint.sh`, Dockerfile = alpine + git/rsync; `build-tasks` branch `tasks/prepareSiteFiles.js`) only **pushes files to other repos / preps website data** — it does **not** assemble a romfs.

**How a developer gets a romfs matching their code:** take the romfs from the **same Re:Lumi release** as the ExLaunch tag you're building (§3). To *change* data, edit Gamedata JSON and rebuild the AssetBundles via the Unity pipeline, then place the unpacked files at the `romfs/Data/StreamingAssets/AssetAssistant/…` paths listed in `Gamedata/Python_tasks/load_files.py`.

**[GAP]** TeamLumi's public website does **not** give a self-contained "build the romfs from scratch" tutorial — it assumes access to the private **Romhack_Unity** project (Unity build step). The website's rom-hacking section covers exefs, scripting, art/Lumitool, but **not** a clean-room romfs build. We will need Romhack_Unity (or to reuse an extracted release romfs) to (re)build data.

---

## 5. Deploy layout (Ryujinx + Atmosphère)

ExLaunch's CMake emits **per-target** layouts (all from the same `main.npdm` + `subsdk9`). Source: `build/Luminescent_ExLaunch/cmake/modules.cmake`:

```
atmosphere :  atmosphere/contents/<TITLE_ID>/exefs/        (+ FTP support)
modmanager :  mods/<game_name>/<module>/contents/<TITLE_ID>/exefs/
ryujinx    :  mods/contents/<TITLE_ID>/<module>/exefs/
yuzu       :  load/<TITLE_ID>/<module>/exefs/
```
(`modules.cmake` lines ~203–206 and ~74–77; FTP install targets push to `~/.config/Ryujinx/` and `~/.local/share/yuzu/`, lines ~53–56.)

Concrete facts for our project:
- **Module ID = 9** (`config.cmake: add_module(9 RomBase …)`) ⇒ subsdk filename is **`subsdk9`** (`modules.cmake: PROPERTY SUBSDK "subsdk${index}"`).
- **TITLE_ID:** BD `0100000011D90000`, SP `010018E011D92000` (`config.cmake` variants).
- The exefs folder contains **`main.npdm`** + **`subsdk9`** (the only two build outputs; `modules.cmake create_npdm`/`create_nso`).

**End-user deploy (from the website install docs):**

- **Ryujinx** (`luminescent-team:docs/installation/ryujinx.mdx`): right-click game → *Open Mods Directory* → extract the `Luminescent/` folder (containing `exefs` + `romfs`) into it.
- **Atmosphère / Switch** (`luminescent-team:docs/installation/atmosphere.mdx`):
  1. Drop **`exefs`** and **`romfs`** folders into `atmosphere/contents/0100000011D90000/` (BD) or `…/010018E011D92000/` (SP). Create folders as needed.
  2. **MOST IMPORTANT STEP:** move the **`.ips`** file out of the `exefs` folder into **`/atmosphere/exefs_patches/Luminescent`** (create if missing; re-do every update).

**The `.ips` patch (critical, and a build gap):**
- The `.ips` is the **exefs patch that makes the loader run `subsdk9`** (the standard exlaunch loader-redirect patch). It is part of the distributed exefs payload.
- **ExLaunch's CMake build does NOT generate the `.ips`** — it only emits `main.npdm` + `subsdk9` (verified: no `.ips`/`exefs_patches` reference anywhere in `Luminescent_ExLaunch` CMake/scripts). The `.ips` ships inside the official `exefs_<ver>.zip` release asset. **[GAP]** For our fork we must reuse the `.ips` from the matching ExLaunch release zip (it is keyed to the build/module, not regenerated per code change) — confirm this when we wire the deploy step. On Ryujinx the `.ips` lives inside the `exefs` folder (alongside `main.npdm`/`subsdk9`); on Atmosphère it must be relocated to `exefs_patches/Luminescent`.

---

## 6. The definitive "good install" checks + gotchas the guide calls out

**Good-install checks** (identical for Ryujinx and Atmosphère — `…/installation/ryujinx.mdx` & `…/atmosphere.mdx`, "Is it working?"):
- **New game:** the language-select screen has a **gold background**, and all languages except English are **crossed out**.
- **EXP Share must be OFF** once you have >1 Pokémon (turn on later via Pokémon Center PC if desired). "If it isn't, you have a bad install."
- **Existing save:** the party screen has **extra options** for nicknaming / changing moves.

**Gotchas / requirements the docs explicitly call out:**
- **Base game must be BD/SP update 1.3.0** — *"Any other update is not supported"*, *"You must be on update 1.3.0 (not 1.1.3)."* You need BOTH the base game file and the update file. (Both install docs.) **← This is the one we got wrong (see below).**
- **Atmosphère `.ips` placement** is "the most important step"; must be re-done on every update.
- **Do NOT run on sysNAND** on a real Switch (ban risk) — use emuNAND. (`…/atmosphere.mdx`.)
- **Do not stack other mods** that don't declare Luminescent compatibility. (Both install docs.)
- **Folders displaying as files** on Switch ⇒ recreate `exefs`/`romfs` as real folders (NX-Shell check). (`…/atmosphere.mdx` "Not working?".)
- **Save-format breaks across versions:** the 1.0.15a JSON save rework "breaks save file compatibility with any previous version"; 2.0↔3.0 saves are incompatible (engine backend change). Save editing requires the **LumiHeX** PKHeX branch, not stock PKHeX. (`…/exefs` release notes; `docs/faq.md`.)
- **Build only on Linux/WSL** ("only been tested with Linux and WSL").
- **Offsets are game-version-specific** — never reuse offsets across mismatched code/data versions (the root cause of our bug; §3).
- VS Code struggles with how hooks are defined; CLion recommended. (`…/exefs/guide.md`.)

---

## 7. The single most important thing we were doing wrong

Two coupled mistakes, one root cause — **layer-version mismatch**:

1. **Base game:** we started from **base/launch BDSP**. TeamLumi requires **BD/SP update 1.3.0** (game + 1.3.0 update). A wrong base update means the offsets the ExLaunch code injects against don't line up.
2. **Code/data pairing:** we ran **ExLaunch 1.0.20a code against 2.2F-era data**. Per §3, ExLaunch tags are published as *"ExeFS Build for X.X of Re:Lumi"* — **code and romfs are released together and bound by offsets/save-format.** Mixing a newer code tag with older data is unsupported and is exactly the failure mode the offset/save-rework versioning warns about.

**Fix:** pin to a single Re:Lumi release — take the **`exefs_<ver>.zip` (incl. its `.ips`)** and the **romfs from that same release**, on **BD/SP 1.3.0**, then layer our ExLaunch fork on the *matching* tag. Don't mix versions across the exefs/romfs boundary.

---

## Open gaps for us to decide (not covered by TeamLumi's public guide)

1. **Romfs from scratch** requires the private **Romhack_Unity** Unity project (AssetBundle build). The website does not document a clean-room romfs build → decide: reuse an extracted release romfs, or obtain Romhack_Unity.
2. **`.ips` provenance for a fork** — confirmed not built by ExLaunch CMake; reuse the matching release's `.ips`. Verify it's invariant to our code changes (it should be: it only redirects the loader to `subsdk9`).
3. **Exact 2.2F⇔ExLaunch-tag mapping** is not published as a table; derive it by matching the ExLaunch release whose notes correspond to the Re:Lumi version we dumped.
4. **PKHeX/save editing** for our fork ⇒ LumiHeX branch (not stock PKHeX), and saves won't migrate across major version jumps.
