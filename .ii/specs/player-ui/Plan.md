# Player-facing Battle Debrief UI — proposal

READ-ONLY research output. No code was written, built, or deployed. All RVAs are for Lumi 2.2F (the
fork's pinned game version), taken from the fork's existing externals headers and
`spike/work/lumi/il2cpp_out/dump.cs`.

## Problem

Today's Battle Debrief renders via the fork's **debug ImGui overlay**
(`build/Luminescent_ExLaunch/src/mod/ui/debrief_panel.cpp`). It is:

- gated behind `#if DEBUG_BUILD` (the whole ImGui stack is installed only in `exl_main` under that
  guard — `mod/main.cpp:121-124`, `exl_imgui_main()` / `exl_debug_menu_main()`),
- only live after the dev menu has been toggled at least once (`Root.displayed`, ZL+ZR), and
- drawn by an nvn-hooked Dear ImGui backend (`common/imgui_backend/imgui_impl_nvn.*`).

It is correct for dev iteration, not shippable to players. The analyzer already produces a finished,
multi-line **text block** — `telemetry::Debrief { char text[4096]; int len; bool ready; }`
(`mod/features/telemetry/debrief.h`). The player-facing problem is therefore narrow: **get that one
string in front of the player using native game UI** at battle end.

The battle-end trigger is already located and working:
`BattleProc.UpdateMainFinalize(float deltaTime)` @ **0x187DA00**, hooked one-shot in
`mod/features/telemetry/battle_end.cpp` (chosen because it fires on every outcome incl. loss/whiteout,
unlike `BTL_SERVER.notifyBattleResult`).

---

## Engine background (ctx7)

Libraries resolved:

- **`/websites/unity3d_manual`** (Unity Manual, benchmark 77.4, High reputation) — used for the
  uGUI/Canvas runtime-UI model.

Key facts relied on (from `/websites/unity3d_manual`):

- uGUI's **`Canvas`** is a `MonoBehaviour` attached to a GameObject; it "manages sorting, rendering, and
  scaling for the UI tree beneath it" (`UIE-Transitioning-From-UGUI.html`). A render mode + a
  `CanvasScaler` configure how/where it draws.
- Runtime UI in uGUI is built from **GameObjects**: you `Instantiate` a prefab
  (`instantiating-prefabs-intro.html`) or `gameObject.AddComponent<T>()` to attach UI components at
  runtime (pattern shown in `VideoPlayer-MigratingFromMovieTexture.html`).
- Text rendering in this Unity generation is **TextMeshPro** (`TMPro.TextMeshProUGUI` /
  `TMPro.TMP_Text`), which BDSP uses pervasively — confirmed by the dump and by the fork's own
  `mod/externals/TMPro/*` wrappers.

Implication for IL2CPP modding: we are **not** loading C# scripts; we call native methods through the
fork's `external<T>(rva, ...)` thunk and read/write object fields by offset (the `ILClass` pattern in
`mod/externals/**`). So "instantiate a Canvas at runtime" means: call IL2CPP `Object.Instantiate` /
`AddComponent` by RVA and wire fields by offset — feasible but heavyweight. Reusing a Canvas the game
already built and just pushing a string into an existing `TMP_Text` is dramatically cheaper. dump.cs is
the authority for which game classes/RVAs exist; ctx7 only frames the uGUI object model.

---

## What the fork already does (precedent that de-risks the work)

The fork is **already a player-facing UI mod**, not just ImGui:

- `mod/features/ui/madrid_battle_ui.cpp` manipulates **live battle uGUI**: it sets TextMeshPro text on
  battle UI components at runtime —
  `((TMPro::TMP_Text::Object*)__this->fields._maxPpText)->set_text(maxPPStr)` (lines ~507/511), drives
  `BattleViewUICanvasBase::Show()/Hide()` (RVAs 0x01d20420 / 0x01d21340), reads `UIManager` singleton,
  and rebuilds layout. This proves the build can push arbitrary TMP strings into the battle scene.
- `mod/features/ev_iv_ui.cpp`, `relumi_dex_ui.cpp`, `hidden_power_ui.cpp`, `uniform_ui.cpp` etc. all
  inject text/widgets into existing game windows.
- Wrappers already exist for the message stack: `mod/externals/Dpr/UI/UIMsgWindowController.h`,
  `Dpr/MsgWindow/MsgWindowManager.h`, `Dpr/MsgWindow/WindowMsgText.h`, `Dpr/MsgWindow/MsgWindowParam.h`,
  `Dpr/UI/UIText.h`, `Dpr/Message/MessageManager.h`, plus `FieldCanvas.h`.

So a player-facing debrief is **additive to a proven pattern**, not greenfield.

### Critical constraint discovered: the message pipeline is *label-driven*

The native message systems take a **message-file label / string ID**, then look up localized text from
the loaded message tables — they do **not** natively accept a raw runtime string:

- `Dpr::UI::UIMsgWindowController::OpenMsgWindow(int messageFileType, String* labelName, ...)`
  @ 0x01a133c0 — takes a `labelName`.
- `FieldCanvas::OpenAreaNameWindow(String* labelName)` @ 0x01786970 — takes a `labelName`.
- Every `MessageTextParseDataModel` builder in dump.cs takes a file+label or `strID`:
  `MessageManager.GetTextParseData(fileName, label, langId)` (dump L379240),
  `GetTextDataModel(label)` (L379649), `BattleStr.MakeStringStd(strID, args)` (L477411), etc.
- The in-battle message primitive `BattleViewUISystem.MSG_Start(MessageTextParseDataModel pStrBuf,
  bool isKeyWait)` @ **0x1E77400** also consumes a *parse-data-model*, not a string.

Our debrief text is generated at runtime and is **not** in any message table. So any option that wants
to use the message window must either (a) bypass the label lookup and write the final string straight
into the underlying `TMP_Text`, or (b) hand-construct a `MessageTextParseDataModel` whose `textSb`
(`System.Text.StringBuilder`, last field of `MessageTextParseDataModel.Fields`) we fill ourselves. (a)
is far simpler and is exactly the technique `madrid_battle_ui.cpp` already uses.

The raw-string bridge already exists: **`System::String::Create(const char*)` @ 0x026fb3e0**
(`mod/externals/System/String.h`) turns our `char[4096]` into a managed `System.String`, and
**`TMPro::TMP_Text::set_text(String*)` @ 0x01e94520** (`mod/externals/TMPro/TMP_Text.h`) /
`UIText::virtual_set_text` (vtable slot 66) writes it onto any text component.

---

## Options

### (a) Reuse the game's message/dialog box window — RECOMMENDED for v1

Show the debrief as a post-battle text box (the same window Pokémon games use for "What will X do?",
NPC dialog, etc.). Most native, fits a Pokémon game, lowest *rendering* effort because the window,
font, frame art, scaling, and input/advance behavior already exist.

Two sub-variants because of the label constraint:

- **(a1) In-battle message window via `BattleViewUISystem` — best fit for "right after the battle".**
  The battle scene owns a message window (`BattleViewUISystem._msgWindow`, field @ 0xD8;
  `_isMessageOpen` @ 0xB2). Reach it from the live battle:
  `BattleViewCore._UISystem_k__BackingField` (`mod/externals/Dpr/Battle/View/BattleViewCore.h:15`) →
  `BattleViewUISystem`. Display methods on that class (RVAs from dump.cs around the class def starting
  L472370):
  - `MSG_Start(MessageTextParseDataModel pStrBuf, bool isKeyWait)` @ **0x1E77400**
  - `MSG_Hide()` @ 0x1E77xxx (adjacent; confirm), `MSG_IsRunnning()`, `CMD_WaitMsg()`
  - field-level fallback: write our string straight onto the message window's `TMP_Text`
    (`WindowMsgText.text` is a `TMPro::TextMeshProUGUI*` at offset 0x10 —
    `mod/externals/Dpr/MsgWindow/WindowMsgText.h`) via `set_text` @ 0x01e94520.

  Effort: **low–medium.** Timing is the real work: `UpdateMainFinalize` @ 0x187DA00 runs during scene
  *teardown*, which may be too late to keep the battle message window alive. Likely need to display
  one or two frames earlier (e.g. hook a finalize-phase step before StopBGM/Shutdown) or hold the
  scene. Multi-page paging (4 KB of text) needs the window's continue/key-wait flow.

- **(a2) Field message window via `UIMsgWindowController` — shows the debrief once back on the
  overworld.** After the battle scene tears down and the field scene is back, open a standard message
  window. The cleanest *open* path is label-driven (`OpenMsgWindow(..., labelName, ...)` @ 0x01a133c0),
  so to show *our* text we'd: open the window with any placeholder label, then overwrite its
  `WindowMsgText.text` TMP via `set_text` @ 0x01e94520 with `String::Create(debrief.text)`. Or
  construct a `MsgWindowParam` (`ctor` @ 0x01ddb1c0, `mod/externals/Dpr/MsgWindow/MsgWindowParam.h`) and
  drive `MsgWindowManager` (`get_IsOpen` @ 0x01dd9910). Effort: **medium.** Less "right after the
  battle" feeling, but timing is far safer (field scene is stable, not tearing down).

  Tradeoff for both (a1/a2): the box is small — a 4 KB multi-dimension debrief needs **paging** into
  several boxes (advance with A), or a condensed one-screen summary. Native paging exists
  (`onFinishedShowAllMessage`, `inputCloseEnabled` in `MsgWindowParam`), but driving it for N pages is
  the bulk of the effort.

### (b) Reuse/extend an existing post-battle result screen

dump.cs result-ish screens: `HallOfFameWindow : UIWindow` (L434413) and `Demo_HallOfFame : DemoBase`
(L398815) — these are the *victory/credits* path, not a per-battle result, and BDSP wild/trainer
battles do **not** present a dedicated "battle result" screen to inject into (the previous telemetry
work already found there is no generic result-notify on the loss path). So there is no off-the-shelf
"BattleResult" window to extend. `UIWindowID` (`mod/externals/UIWindowID.h`) enumerates ~74 windows
(BAG, REPORT, DIALOG=60, HALLOFFAME=59, BADGE_GET=56…) — DIALOG (60) is effectively option (a2). 
Effort: **medium–high** with **low feasibility / poor fit** — repurposing HallOfFame is hacky and the
generic `CreateUIWindow<T>(UIWindowID)` (`UIManager` @ 0x01cf9f20) still needs a window class whose
content we can fill with arbitrary text, which loops back to a TMP `set_text`. Not recommended.

### (c) Custom Unity uGUI canvas instantiated at runtime

Build our own Canvas + panel + `TextMeshProUGUI` at runtime via IL2CPP calls (Instantiate / AddComponent
by RVA, set RectTransform/CanvasScaler/sortingOrder fields by offset, attach a TMP font asset, set
text). Most flexible (full control over layout, scroll, our own styling — a true "debrief screen").
Most work: we own creation, lifetime, input, font-asset acquisition (TMP needs a loaded font/material —
simplest is to clone one off an existing game `TMP_Text`), camera/canvas sorting, and teardown. No
existing fork code instantiates a fresh Canvas from scratch (it only *manipulates* existing ones), so
this is the only genuinely new RE/engineering surface. Effort: **high.** Good as a v2 if the message
box proves too cramped for the full 3-dimension debrief.

### (d) ImGui, but release-safe (compile the overlay into release / always-on)

Drop the `#if DEBUG_BUILD` gates and the ZL+ZR/`Root.displayed` gate so the debrief ImGui window draws
in a shipping build. Lowest code effort (delete guards + a flag), reuses the existing
`debrief_panel.cpp` verbatim. But it is still **debug-flavored**: ImGui's look (raw monospaced window,
title bar, no game font/frame art, mouse-centric), it ships the whole nvn ImGui backend + shader
compiler into release, and it doesn't read as a Pokémon UI. Also the current panel only renders after
the dev input system has been toggled once; making it always-on means initializing the ImGui layer
unconditionally at boot (perf + risk on real hardware untested). Effort: **low**, feasibility **high**,
but **not a real player UI** — acceptable only as a stopgap.

---

## Recommendation (v1)

**Option (a) — reuse the game's native message window — using direct `TMP_Text.set_text` to bypass the
label-lookup constraint.** Prefer **(a2) field message window** for v1 because the timing is safe
(stable field scene, no teardown race), then graduate to **(a1) in-battle** if "immediately at the end
of the fight" is required.

Concrete call path for (a2):

1. Keep the existing one-shot battle-end trigger: `BattleProc.UpdateMainFinalize` @ **0x187DA00**
   (`battle_end.cpp`) sets a "debrief pending" flag instead of opening the ImGui panel.
2. On the next stable field frame (e.g. a `FieldCanvas`/field-update hook, or poll
   `MsgWindowManager::get_IsOpen` @ 0x01dd9910 to ensure no other dialog is up), open a message window:
   - get `UIMsgWindowController` (construct via `ctor` @ 0x01a140a0, or reuse the field's instance),
     call `OpenMsgWindow(msgFileType, placeholderLabel, isWait=true, isBatch=false, onFinished,
     onClose)` @ **0x01a133c0**;
   - then overwrite the displayed text: take the window's `WindowMsgText` (`text` field =
     `TMPro::TextMeshProUGUI*` @ 0x10, `mod/externals/Dpr/MsgWindow/WindowMsgText.h`) and call
     `TMP_Text::set_text` @ **0x01e94520** with `System::String::Create(telemetry::debrief().text)`
     @ **0x026fb3e0**.
3. For >1 box of text, page the debrief: split `debrief.text` into screen-sized chunks and re-`set_text`
   on each A-press / `onFinishedShowAllMessage`, or condense the analyzer output to a one-screen summary
   for v1 and keep the full block in the log.

Why this path: lowest-risk rendering (native window/font/frame already exist and are proven settable by
`madrid_battle_ui.cpp`), it reads as a Pokémon UI, it reuses the analyzer string verbatim, and it does
not require shipping ImGui. The only genuinely new work is **timing + paging**, not UI construction.

Game classes/methods/RVAs the v1 would use:

| Purpose | Class / member | RVA | Source |
|---|---|---|---|
| Battle-end trigger (already hooked) | `BattleProc.UpdateMainFinalize(float)` | 0x187DA00 | `battle_end.cpp` |
| Raw `char*` → managed string | `System.String.Create(const char*)` | 0x026fb3e0 | `externals/System/String.h` |
| Write arbitrary text to a TMP component | `TMPro.TMP_Text.set_text(String*)` | 0x01e94520 | `externals/TMPro/TMP_Text.h` |
| (a2) Open field message window | `Dpr.UI.UIMsgWindowController.OpenMsgWindow(int,String*,bool,bool,Action*,Action*)` | 0x01a133c0 | `externals/Dpr/UI/UIMsgWindowController.h` |
| (a2) Close it | `UIMsgWindowController.CloseMsgWindow()` | 0x01a13610 | same |
| (a2) Construct controller / param | `UIMsgWindowController.ctor` / `MsgWindowParam.ctor` | 0x01a140a0 / 0x01ddb1c0 | same / `MsgWindowParam.h` |
| (a2) Is a dialog already open? | `Dpr.MsgWindow.MsgWindowManager.get_IsOpen()` | 0x01dd9910 | `externals/Dpr/MsgWindow/MsgWindowManager.h` |
| Message window's text component | `Dpr.MsgWindow.WindowMsgText.text` (TextMeshProUGUI*) | field @ 0x10 | `externals/Dpr/MsgWindow/WindowMsgText.h` |
| (a1) In-battle message window | `BattleViewUISystem.MSG_Start(MessageTextParseDataModel,bool)` | 0x1E77400 | dump.cs L472561 |
| (a1) Reach the in-battle UI system | `BattleViewCore._UISystem_k__BackingField` | field | `externals/Dpr/Battle/View/BattleViewCore.h:15` |
| (a1) Battle msg window text fallback | `BattleViewUISystem._msgWindow` (MsgWindow*) | field @ 0xD8 | dump.cs L472450 |

---

## What is unknown / needs an in-game spike

These cannot be confirmed from dump.cs alone:

1. **Lifetime of the battle message window at `UpdateMainFinalize` (0x187DA00).** Finalize runs during
   teardown; the in-battle `MSG_Start` path (a1) may render too late or against a half-disposed window.
   Spike: at the hook, log whether `BattleViewCore._UISystem` and `_msgWindow` are non-null and whether
   `MSG_Start` visibly shows text. If not, find an earlier finalize-phase step to hook.
2. **`set_text` on a window the game also drives.** Writing a TMP string into a window opened via the
   label path may be overwritten by the window's own coroutine/typewriter on the next frame, or
   conversely our text may not paginate. Spike: open via `OpenMsgWindow`, then `set_text` next frame,
   observe persistence and whether the A-button advance/close still works.
3. **Paging API behavior for arbitrary multi-line text.** Whether the native window auto-wraps/paginates
   our 4 KB block or truncates it. Spike: feed a long string and watch box behavior;
   `MsgWindowParam.onFinishedShowAllMessage` / `inputCloseEnabled` are the levers to test.
4. **Font/material when bypassing the label path.** Setting text directly should reuse the window's
   existing TMP font asset (so glyphs render), but unconfirmed for arbitrary ASCII/long content. Spike:
   verify rendering with the debrief's actual characters (newlines, arrows, ×, type names).
5. **Which field hook gives the first stable post-battle frame** for (a2), and whether a "debrief
   pending" flag survives the battle→field scene transition. Spike: instrument candidate field-update
   entry points and confirm ordering relative to scene reload.
6. **Release-build viability of the message path.** All current telemetry/debrief code is under
   `#if DEBUG_BUILD`. A player-facing path must move the *display* code (and the `0x187DA00` hook)
   outside the debug gate; needs a confirmed CMake Release build that still boots on real hardware
   (today's builds are always Debug per `docs/codebase_docs/dev-tooling.md`).

---

## How the existing debrief text plugs in

No analyzer changes needed. `telemetry::debriefAnalyze()` already renders a finished multi-line block
into `telemetry::debrief().text` (`char[4096]`, with `.len` and `.ready`), consumed today by both the
ImGui panel and the logger (`battle_end.cpp` logs it between `[DEBRIEF-BEGIN]`/`[DEBRIEF-END]`). The
player UI simply substitutes the *display sink*:

- ImGui today: `ImGui::TextUnformatted(d.text, d.text + d.len)` (`debrief_panel.cpp:49`).
- Player UI: `String* s = System::String::Create(d.text); tmpText->set_text(s);` (RVAs above),
  optionally split into pages for the message box.

The trigger (`fireDebriefOnce()` in `battle_end.cpp`) stays; only its last line changes from
`debriefPanelShow()` to "raise debrief-pending → open native window when safe."
