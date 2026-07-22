---
last_updated: 2026-06-05
purpose: Mine SHIPPED Luminescent patterns to fix the two stuck out-of-band features.
scope: READ-ONLY research + recommendation. No code edits made.
cross_links:
  - docs/codebase_docs/native-ui.md   (message-window subsystem map)
  - docs/codebase_docs/battle-ui.md   (command-UI / action-list map)
  - .ii/specs/player-ui/Plan.md        (prior player-window options analysis)
---

# UI-reuse: copy proven Luminescent patterns for the two stuck features

Both stuck features fight the engine out-of-band. The fork already ships working
precedents for each. This doc traces the **proven, shipped** flow for each, identifies
the exact step we are missing, and gives a concrete reuse recommendation.

> RVA convention matches the two cross-link docs: dump.cs prints `0x1A133C0`; externals
> headers write `0x01a133c0`. Identical addresses.

---

## PROBLEM 1 — Show a custom runtime message to the player that RENDERS

### 1.1 Current behavior (confirmed failing)

`build/Luminescent_ExLaunch/src/mod/features/telemetry/debrief_player_window.cpp`
(v3) drives a hand-rolled state machine from a **`GameManager.OnUpdate` trampoline**
(`@0x2CD2000`, installed L348) and opens the field window with the **bare static
helper**:

- `debrief_player_window.cpp:262` → `Dpr::MsgWindow::MsgWindowManager::OpenMsg(param)`
  (static `@0x1DD9990`).
- Then walks `MsgWindow → WindowMessage → MsgTextContainer → WindowMsgText[0] → TMP`
  and `set_text(...)` (L311–326).

In-game it OPENS (label `ss_bag`/`SS_bag_015` resolves, `msgState` reaches
FinishedOpen=2, text is written) but **no box renders** — it stalls at FinishedOpen and
never animates to display. `native-ui.md` §"In-game findings" confirms the same shape:
the open path runs, the state machine ticks, set_text succeeds, **but nothing is drawn**.

### 1.2 The SHIPPED pattern (what actually renders)

**NO shipped fork feature opens a player message via the bare static
`MsgWindowManager.OpenMsg`.** Every feature that shows text and renders does it through a
**`UIWindow`/`UIMsgWindowController` instance that the active UI scene ticks every
frame**. There are two shipped variants:

#### Variant A — `UIWindow.OpenMessageWindow` (vtable slot 15) — settings descriptions

`build/Luminescent_ExLaunch/src/mod/features/more_settings.cpp:304`
(`SettingWindow$$OpenDescriptionMessageWindow`, REPLACE @0x01d41c30):

```c
auto param = Dpr::MsgWindow::MsgWindowParam::newInstance();
param->fields.useMsgFile = Dpr::Message::MessageManager::get_Instance()
                              ->GetMsgFile(System::String::Create("ss_option"));
param->fields.labelName        = <selected item's _descMessagelabel>;
param->fields.inputEnabled     = true;
param->fields.inputCloseEnabled = false;
__this->virtual_OpenMessageWindow(param);     // <-- NOT MsgWindowManager.OpenMsg
```

- `virtual_OpenMessageWindow` is the **UIWindow virtual at vtable slot 15**
  (`externals/Dpr/UI/SettingWindow.h:42,64,80` — `_15_OpenMessageWindow`). It is invoked
  on the live `SettingWindow` instance, i.e. **a UI scene that is already up and being
  ticked**. The SettingWindow's own `OnUpdate` is what drives the message window to
  render (the window's `OnUpdate` is reached through the scene, not through a global
  hook). `more_settings.cpp:436–438` even **explicitly registers `SettingWindow.OnUpdate`
  into the Sequencer tick** when the window opens — proving the render depends on a
  per-frame tick that the scene owns.
- This is a **shipped settings-description box** → it demonstrably renders in-game.

#### Variant B — `UIMsgWindowController.OpenMsgWindow(...)` — bag / move-tutor key items

The highest-level "show a message" entry point, used by multiple shipped key items:

- `features/key_items/incense_burner.cpp:71,130`
  `uiBag->fields.msgWindowController->OpenMsgWindow(0, label, true/false, batch, …)`
- `features/key_items/pro_vitamin_case.cpp:151,206,219` (same idiom)
- `features/key_items/infinite_repel.cpp:46`
- `features/move_tutor_relearner.cpp:208,226,245`
  `__this->fields.msgWindowController->OpenMsgWindow(3, label, true, false, onFinished, …)`
  driven from **inside `UIWazaManage$$OnUpdate`** (the scene tick).

Signature (`externals/Dpr/UI/UIMsgWindowController.h:26`, `@0x01a133c0`):
```c
OpenMsgWindow(int32_t messageFileType, String* labelName, bool isWait,
              bool isBatchDisplay, Action* onFinishedMessage, Action* onCloseWindow)
```
`MessageFileType` enum (native-ui.md §6): **Bag=0**, LevelUp=1, Seal=2, WazaRemember=3,
Zukan=4, MysteryGift=5, Evolve=6.

The controller has its own `OnUpdate(float)` (`@0x01a13de0`,
`UIMsgWindowController.h:34`) — **the OWNER UI scene must tick it.** In every shipped
use, the controller is a **field of an active UI scene object** (`UIBag.msgWindowController`
@0x118, `UIWazaManage.msgWindowController`, `UILevelUp`, `UIZukanRegister`), so the scene's
own `OnUpdate` ticks `controller.OnUpdate(dt)` every frame and the box renders + advances.

### 1.3 The render/tick step our window is MISSING

native-ui.md §2 ("Key insight") and §5 already nailed the mechanism: a message box only
**stays visible and animates because its OWNER calls `OnUpdate(dt)` on it every frame.**

Our v3 opens through `MsgWindowManager.OpenMsg` and then **relies on the manager's own
private `OnUpdate` (`@0x1DD9580`) to tick the window.** The header claims it does
(`MsgWindowManager.h:41` "the manager ticks its own window"). The in-game result proves
that, when WE open it out-of-band from a `GameManager.OnUpdate` trampoline on a quiet
overworld frame, **either the manager is not driving its window OnUpdate at that moment,
or the window's canvas/animator never advances past FinishedOpen** — i.e. there is no
scene-owned tick equivalent to what more_settings (SettingWindow.OnUpdate) and the key
items (UIBag/UIWazaManage.OnUpdate ticking `controller.OnUpdate`) provide.

**In short: the working precedents render because an ACTIVE UI SCENE ticks the message
window/controller every frame. Our debrief opens a window with no scene owning/ticking it
— so it freezes at FinishedOpen.** That is the missing step.

### 1.4 RECOMMENDED reuse for `debrief_player_window.cpp`

Confidence is highest on the diagnosis (the missing per-frame tick / scene owner) and
medium on the precise fix, because the fork has **no shipped precedent for an unsolicited
field message with no UI scene up** — every working case rides an already-open UI scene
or controller. Options, in order of how closely they mirror shipped code:

**(R1) [recommended, medium-high confidence] Self-tick the opened window every frame.**
We already own a per-frame global hook (`GameManager.OnUpdate` @0x2CD2000). After
`OpenMsg` returns the live `MsgWindow*` (`s_openedWindow`, L262), **call
`s_openedWindow->OnUpdate(deltaTime)` (`MsgWindow.OnUpdate` @0x1FAE530, native-ui.md §2)
on every subsequent field frame** until it closes — i.e. become the owner the manager
isn't being for our out-of-band open. This directly supplies the missing tick that
§1.3/native-ui.md §2 identify, using the global hook we already have. We must pass the
real `deltaTime` (already a param of the trampoline at
`debrief_player_window.cpp:337`). This is the smallest change and mirrors the principle
("the box renders only while something ticks OnUpdate") without needing a UI scene.
- Add the `OnUpdate(float)` wrapper to `externals/Dpr/MsgWindow/MsgWindow.h` (it is
  mapped in native-ui.md §2 at `0x1FAE530` but not yet wrapped in the header).
- [SPIKE] confirm the manager isn't ALSO ticking it (double-tick); if it is, R1's symptom
  would differ — but the observed freeze at FinishedOpen says it is NOT being ticked, so
  R1 should unstick it.

**(R2) [higher fidelity to shipped code, more plumbing] Drive a `UIMsgWindowController`.**
Instead of the bare manager, instantiate/borrow a `UIMsgWindowController` and call
`OpenMsgWindow(0 /*Bag*/, "SS_bag_015", isWait=false, isBatchDisplay=true, …)` exactly as
incense_burner/pro_vitamin_case do — then **tick `controller->OnUpdate(deltaTime)` from our
GameManager hook** (the key items get this tick from UIBag.OnUpdate; on the bare overworld
we must supply it ourselves, same as R1). This reuses the exact shipped call shape
(`OpenMsgWindow` @0x1A133C0) and its built-in open→render→advance handling, but requires a
live controller instance (the field/global one is not obviously exposed the way
`UIBag.msgWindowController` is). [SPIKE] whether a standalone controller can be `ctor()`'d
(`@0x1A140A0`) and pointed at the field MsgWindow without a UIBag scene.

**(R3) [lowest risk to ship, abandons native box] Keep the ImGui debrief panel as the
player surface.** `src/mod/ui/debrief_panel.cpp` already renders the debrief reliably
(it is the current dev fallback). If the native box keeps fighting us, this is the
shipped-and-working path; the native window becomes best-effort only. (Already the
documented stance in `debrief_player_window.cpp:60–61`.)

**Bottom line for P1:** the working flow is *open through a scene-ticked
window/controller* (more_settings: `virtual_OpenMessageWindow`; key items:
`controller.OpenMsgWindow`). We open a window with **no owner ticking its OnUpdate** —
so it freezes at FinishedOpen. **Add the per-frame `MsgWindow.OnUpdate(dt)` tick (R1),
or borrow a `UIMsgWindowController` and tick it (R2).**

---

## PROBLEM 2 — Drive the battle command UI (auto-battle Fight+move)

### 2.1 Is `TryDriveActionList` even CALLED? — the SEAM

**It IS wired into the call site, but the call site itself is conditionally installed and
is very likely NOT installed in the failing run.** Trace:

- `auto_battle::TryDriveActionList(...)` is defined in
  `features/auto_battle.cpp:132` and **called at**
  `features/ui/madrid_battle_ui.cpp:292`, at the top of the
  **`BUIActionList$$OnUpdate` HOOK_DEFINE_REPLACE** (declared L273), after two early
  returns (`!_IsFocus` L279, `isButtonAction` L282).
- That REPLACE is installed by `exl_madrid_ui_main()` at
  `madrid_battle_ui.cpp:772` → `InstallAtOffset(0x01e8bdb0)`.
- **`exl_madrid_ui_main()` is gated behind a feature flag**:
  `features/main.cpp:94`  `if (IsActivatedFeature(array_index(FEATURES, "Madrid UI"))) exl_madrid_ui_main();`
- `IsActivatedFeature` reads `ACTIVATED_FEATURES[]` (`activated_features.cpp:92`), which is
  populated from a **romfs JSON** `MainFeatures["Madrid UI"]`
  (`romdata/feature_status.cpp:11–18`). "Madrid UI" is feature index in
  `data/features.h:44`.

**The contradiction that pins the seam:** the BUITargetSelect trampoline IS firing in-game
(`target-select OnSubmit done` logs). But that trampoline is installed by
**`exl_auto_battle_main()`, which is called UNCONDITIONALLY from
`features/battle.cpp:36`** (and AGAIN from `madrid_battle_ui.cpp:800`). So target-select
auto-commit works **regardless of the Madrid UI flag**, whereas action-list driving
(`TryDriveActionList`) only runs **if Madrid UI is active.**

→ **If "Madrid UI" is OFF in the active feature profile, `BUIActionList$$OnUpdate` REPLACE
is never installed → the stock native action-list `OnUpdate` runs → `TryDriveActionList`
is NEVER called → zero `TryDriveActionList entry/gate/action=FIGHT` logs — while the
unconditionally-installed BUITargetSelect trampoline still fires.** This matches the
observed symptom EXACTLY. **[SPIKE]** confirm the runtime value of
`MainFeatures["Madrid UI"]` in the loaded romfs profile (not present in this source tree;
ships in romfs). This is the #1 suspect and is verifiable from a single log line / the
profile JSON.

Secondary note (also worth fixing): `exl_auto_battle_main()` is called **twice**
(`battle.cpp:36` and `madrid_battle_ui.cpp:800`), so
`AutoBattle_BUITargetSelect_OnUpdate::InstallAtOffset(0x1D296D0)` installs twice. A
double trampoline install is at best redundant and at worst stacks two trampolines on one
RVA. [SPIKE] confirm exlaunch's behavior on double-install; de-dup to one call site.

### 2.2 The PROVEN action-commit pattern (the fork's own manual path)

The fork's manual A-press path IS the proven commit sequence (battle-ui.md §2.2,
madrid_battle_ui.cpp:370–385). `TryDriveActionList` already mirrors it
**byte-for-byte** — so once it is actually called, it is correct:

```c
// the canonical Fight+move commit (madrid manual A path; auto_battle mirrors it):
if (wazaList->_CurrentIndex in [0, _wazaCount)) {
    wazaList->OnSubmit();                         // BUIWazaList.OnSubmit @0x1D2C6E0 — validates move
    if (wazaList->_IsValid) {
        SubmitActionButton(actionList, 0 /*Fight*/);   // madrid_battle_ui.cpp:57 — sets isButtonAction,
                                                       // _CurrentIndex=0, _IsValid = button->Submit()
        return;
    }
}
```

`SubmitActionButton` contract (madrid_battle_ui.cpp:57–64): gated on `_IsFocus &&
!isButtonAction`, sets `isButtonAction=true`, `_CurrentIndex=index`, `_IsValid =
actionButtons[index]->Submit()`. The engine then harvests `_actionList._Result` /
`_IsValid` in `CMD_UI_SelectAction_Wait` (REPLACE @0x01e764a0,
madrid_battle_ui.cpp:672) and routes FIGHT. Move selection is folded into the action-list
frame — `CMD_UI_SelectWaza_Start` is an intentional **no-op** ("skip to combat",
madrid_battle_ui.cpp:706–713). So there is no separate waza-select loop to drive; the
single `BUIActionList$$OnUpdate` frame is the whole commit. This is the minimal correct
way and `TryDriveActionList` already implements it (auto_battle.cpp:198–248).

`BUIAutoPilot` (the catch tutorial's autopilot, battle-ui.md §4.4) is NOT a usable
precedent: its only built `AutoPilotMode` is `Capture=1` (no Fight+move mode) and the
command scripts are internal (signatures-only). The fork's own manual button layer is the
right thing to mirror — which auto_battle does.

### 2.3 RECOMMENDED reuse for `auto_battle.cpp`

**(R1) [recommended, high confidence] Guarantee the call site installs.** The fix is NOT
in `TryDriveActionList`'s body (it already mirrors the proven manual path). The fix is to
ensure `BUIActionList$$OnUpdate` REPLACE is installed whenever Auto Battle can be used:
- Either enable `MainFeatures["Madrid UI"]` in the active romfs profile (verify first —
  §2.1 [SPIKE]), since the player command UI depends on it anyway, **or**
- Decouple the action-list driver install from the Madrid feature flag: install
  `BUIActionList$$OnUpdate` (or at minimum the `TryDriveActionList` seam) from the same
  unconditional path that already installs the target trampoline
  (`exl_auto_battle_main()` in `battle.cpp:36`). NOTE: the REPLACE at 0x01e8bdb0 IS the
  whole Madrid command loop — installing it without the rest of Madrid UI may be
  inconsistent; prefer enabling Madrid UI as a whole. [SPIKE] confirm the intended
  coupling (is auto-battle meant to require Madrid UI?).
- De-duplicate the double `exl_auto_battle_main()` call (§2.1).

**(R2) [hardening, medium confidence — from battle-ui.md §5] Make the driver robust once
it runs.** battle-ui.md §5.2/§5.3 flag two real follow-on risks that only surface AFTER
the seam is fixed:
- **Iterate ALL `_wazaCount` moves** before deferring (current code tries idx then
  idx+1 in a loop already at auto_battle.cpp:218–228 — this is actually fine; verify it
  covers all slots and add a deterministic fallback, e.g. Run, if none validate).
- **Target trampoline:** only treat the turn as handled when `OnSubmit` actually set
  `_IsValid`; if it didn't, fall through to `Orig` / `SetFocus` a legal index rather than
  returning early on an un-committed state (battle-ui.md §5.1, auto_battle.cpp:279–285).

**Bottom line for P2:** `TryDriveActionList` is correct and is wired into
`BUIActionList$$OnUpdate:292` — but that hook is **only installed when the "Madrid UI"
feature flag is on** (`main.cpp:94`), while the target trampoline installs
unconditionally (`battle.cpp:36`). Zero action-list logs + working target logs ⇒ **the
Madrid UI hook isn't installed in the failing run.** Fix the install gating (R1); the
commit pattern itself is already the proven one.

---

## Confidence summary

| Item | Confidence | Basis |
|---|---|---|
| P1 diagnosis (missing per-frame OnUpdate tick / scene owner) | High | native-ui.md §2/§5 + every shipped render path rides a scene-ticked window/controller; none use bare `OpenMsg`. |
| P1 fix R1 (self-tick `MsgWindow.OnUpdate(dt)` from our hook) | Medium-High | Directly supplies the documented missing tick; no shipped unsolicited-field-message precedent to copy verbatim ([SPIKE]). |
| P1 fix R2 (borrow `UIMsgWindowController`) | Medium | Exact shipped call shape (incense_burner etc.) but needs a live controller w/o a UI scene ([SPIKE]). |
| P2 seam (Madrid UI flag gates the action-list install) | High | `main.cpp:94` gating vs `battle.cpp:36` unconditional target install; symptom (target logs yes, action logs no) matches exactly. Runtime flag value is the only [SPIKE]. |
| P2 commit pattern (mirror manual A-press) | High | `TryDriveActionList` already byte-for-byte mirrors madrid_battle_ui.cpp:370–385; battle-ui.md §2.2/§4.1 confirm. |

## Concrete file/line index
- P1 ours: `build/Luminescent_ExLaunch/src/mod/features/telemetry/debrief_player_window.cpp:262,311–326,337,348`
- P1 precedent A: `.../features/more_settings.cpp:304–320,436–438`; `externals/Dpr/UI/SettingWindow.h:42,64,80`
- P1 precedent B: `.../features/key_items/incense_burner.cpp:71,130`, `pro_vitamin_case.cpp:151,206,219`, `infinite_repel.cpp:46`, `move_tutor_relearner.cpp:208,226,245`; `externals/Dpr/UI/UIMsgWindowController.h:26,34`
- P1 tick RVAs: `MsgWindow.OnUpdate @0x1FAE530`, `UIMsgWindowController.OnUpdate @0x1A13DE0`, `MsgWindowManager.OnUpdate @0x1DD9580` (native-ui.md §2/§6)
- P2 ours: `.../features/auto_battle.cpp:132,198–248,254–287,289–292`; `auto_battle.h:39,47`
- P2 call site + install: `.../features/ui/madrid_battle_ui.cpp:292,370–385,772,800`
- P2 gating: `.../features/main.cpp:94`; `.../features/battle.cpp:36`; `data/features.h:44`; `romdata/feature_status.cpp:11–18`; `activated_features.cpp:92`
- P2 commit primitives: `madrid_battle_ui.cpp:57–64 (SubmitActionButton)`, `:66–91 (SelectWazaButton)`, `:672 (CMD_UI_SelectAction_Wait)`, `:706–713 (SelectWaza_Start no-op)`
