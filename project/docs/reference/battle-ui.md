---
last_updated: 2026-06-05
last_commit: 0c3cf3e
---

# BDSP / Luminescent battle UI system (RE reference)

**What this is.** The one authoritative map of how the player's in-battle command UI works —
the action list, the move (waza) list, target select, the submit/ready contract, and the
per-frame `OnUpdate` driving model — **grounded in how the Luminescent (Madrid) rewrite actually
drives it.** Written so the auto-battle driver and the player debrief stop guessing at the UI.

**Authority.** The primary reference is the fork's own rewrite,
`build/Luminescent_ExLaunch/src/mod/features/ui/madrid_battle_ui.cpp` (800 lines, read in full),
plus its externals wrappers under `src/mod/externals/Dpr/Battle/View/UI/*.h` and
`.../Systems/BattleViewUISystem.h`. Native class/RVA/field/enum facts are confirmed against
`spike/work/lumi/il2cpp_out/dump.cs` (Lumi 2.2F, the pinned build) and cited inline. Anything
dump/source cannot decide is flagged **[SPIKE]**.

**Cross-links (do not duplicate).** The message-window subsystem (`MsgWindow`,
`BattleViewUISystem._msgWindow @0xD8`, the `MSG_*` / `CMD_StartMsg*` family) is fully mapped in
`docs/codebase_docs/native-ui.md` — this doc covers the **command UI** (action/waza/target) and
references native-ui.md for messages.

> RVA convention: dump.cs prints `0x1D2C6E0`; the externals headers write the same address
> lowercase-padded `0x01d2c6e0`. Identical addresses. Field offsets quoted as "@0xNN" are dump.cs
> *absolute* object offsets (they include the 0x10 il2cpp object header); the externals `Fields`
> structs are header-relative — see the offset note in native-ui.md §1.

---

## 1. Architecture

### 1.1 The object chain

```
BattleViewCore  (singleton; getClass()->initIfNeeded(); get_Instance())
  ._UISystem_k__BackingField  ──►  BattleViewUISystem : MonoBehaviour   (dump.cs L472370, TDI 9652)
                                      ._actionList   @0x38  BUIActionList     (TDI 9429)
                                      ._wazaList     @0x40  BUIWazaList       (TDI 9457)
                                      ._wazaDescription@0x48 BUIWazaDescription
                                      ._pokeBallList @0x70  BUIPokeBallList
                                      ._targetSelect @0x80  BUITargetSelect   (TDI 9451)
                                      ._cursor       @0x90  Cursor
                                      ._msgWindow    @0xD8  MsgWindow         (see native-ui.md)
                                      ._actionParam  @0x110 SelectActionParam
                                      ._currentPoke  (set in CMD_UI_SelectAction_Start)
                                      ._autoPilot    @0x138 BUIAutoPilot      (TDI 9692)
```

Every sub-controller (`BUIActionList`, `BUIWazaList`, `BUITargetSelect`, `BUIPokeBallList`,
`BUISituation`, …) derives from **`BattleViewUICanvasBase`** (a `MonoBehaviour`), which is where
the shared state/ready flags live (§2.1). They each implement the engine's slotted virtuals —
`Startup()` (slot 5), `OnUpdate(float)` (slot 8), `PreparaNext(bool)` (slot 9), `ForceHide` (slot
10), `OnShow()` (slot 11), `OnHide()` (slot 12), `get_IsValid` (slot 4), `get_Result` (slot 16).
The interesting ones implement `IResultable<T>`: `BUIActionList : IResultable<BtlAction>`,
`BUIWazaList : IResultable<int>`, and `BUITargetSelect` exposes `Result : BtlPokePos`.

### 1.2 What the Madrid rewrite replaces vs leaves native

`exl_madrid_ui_main()` (madrid_battle_ui.cpp L771–801) installs these hooks:

| Target | RVA (InstallAtOffset) | Kind | Effect |
|---|---|---|---|
| `BUIActionList.OnUpdate` | `0x01e8bdb0` | **REPLACE** | **The whole command loop lives here** (§2.2). Polls `BtlvInput` each frame and drives both the action list *and* the waza list. |
| `BUIActionList.OnSubmitPokeBall` | `0x01e8c1b0` | TRAMPOLINE | gates ball menu, hides waza list |
| `BUIPokeBallList.OnCancel` | `0x01d221b0` | TRAMPOLINE | re-shows waza list on cancel |
| `BUIWazaList.OnUpdate` | `0x01d2c490` | **REPLACE → no-op** | "Do nothing, the OnUpdate is done in BUIActionList$$OnUpdate" (L445–449). Waza list does NOT self-drive. |
| `BUIWazaList.OnShow` | `0x01d2cb70` | REPLACE | sets `_IsFocus=false, _IsShow=true, _animationState=2`, hides cursor |
| `BUIWazaList.Initialize` | `0x01d2b800` | TRAMPOLINE | post-init: gimmick icons + `SelectWazaButton(0)` default |
| `BUIWazaButton.Initialize` | `0x01d2a8f0` | REPLACE | custom move button render (TMP name/PP/affinity) |
| `BUIWazaDescription.Initialize` | `0x01d2aea0` | TRAMPOLINE | + damage-type icon |
| `BUIWazaDescription.SetWazaDamageType` | `0x01d2b3c0` | REPLACE | damage-type icon |
| `BattleViewUISystem.SwitchActionListCoroutine.MoveNext` | `0x01e7efe0` | REPLACE | re-implements the show/hide action+waza coroutine step |
| `BattleViewUISystem.CMD_UI_SelectAction_Start` | `0x01e75c40` | REPLACE | opens action+waza list for a poke (§2) |
| `BattleViewUISystem.CMD_UI_SelectAction_Wait` | `0x01e764a0` | REPLACE | the per-frame "did the player commit?" poll (§2) |
| `BattleViewUISystem.CMD_UI_SelectAction_ForceQuit` | `0x01e76590` | REPLACE | force-hide action list |
| `BattleViewUISystem.CMD_UI_SelectWaza_Start` | `0x01e765a0` | **REPLACE → no-op** | "skip to combat" — move selection is folded into the action-list frame, so the engine's separate SelectWaza phase is intentionally inert |
| `BattleViewUISystem.CMD_UI_SelectWaza_Wait` | `0x01e76ac0` | REPLACE | handles cancel-back from target select |
| `BattleViewUISystem.CMD_UI_SelectWaza_End` | `0x01e76b40` | REPLACE | hide the UI |
| `BattleViewUISystem.CMD_UI_SelectWaza_ForceQuit` | `0x01e76b70` | REPLACE | hide the UI |
| `BTL_CLIENT.selact_Fight Seq7 (SEQ_WAIT_UNSEL_WAZA_MSG)` | `0x01f54570` | INLINE | re-routes the engine's "unselect waza" sequence step back through `CMD_UI_SelectAction_Start` |

**Left native (the Madrid layer does NOT rewrite):**
- `BUITargetSelect.OnUpdate` (`0x1D296D0`) and its private `OnSubmit` (`0x1D29DF0`) — the doubles
  target picker runs entirely on the stock engine code. This is the seam auto_battle hooks (§3.3).
- `BattleViewUISystem.CMD_UI_SelectTarget_Start/Wait/ForceQuit` (`0x1E76B90 / 0x1E76BD0 /
  0x1E76C30`) — untouched.
- `BUIAutoPilot` (the capture-tutorial autopilot, §4.4) — untouched.

### 1.3 The driving model: one fat `OnUpdate`

The native game gives each canvas its own `OnUpdate`. The **Madrid rewrite collapses the player
command flow into a single per-frame driver**: `BUIActionList.OnUpdate` (the REPLACE at
`0x01e8bdb0`) reads input and manipulates *both* `_actionList` and `_wazaList`; `BUIWazaList.OnUpdate`
is a deliberate no-op. So "the player's hands on the controller" for action+move is one function.
Target select is the exception — it still ticks on its own native `OnUpdate`.

The engine side is a **polled command sequence**, not callbacks: `BTL_CLIENT` runs
`CMD_UI_SelectAction_Start` once, then calls `CMD_UI_SelectAction_Wait` **every frame** until it
returns a non-`NULL` `BtlAction`. The UI's job each frame is only to flip ready/result flags; the
engine harvests them on its next `_Wait` poll. This polled/flag model is the load-bearing fact for
driving the UI (§3, §4).

---

## 2. The command flow (player must choose → committed action)

### 2.1 The shared ready/state flags (on `BattleViewUICanvasBase`)

Every command sub-controller carries these (externals `BattleViewUICanvasBase.h`; offsets are the
header-relative `Fields` members after the base MonoBehaviour fields):

| Flag | Meaning | Who sets it |
|---|---|---|
| `_IsFocus_k__BackingField` | This control currently owns input. **The gate every action checks first.** | engine/show path; `OnShow` |
| `_IsShow_k__BackingField` | Canvas is shown | Show/Hide |
| `_IsValid_k__BackingField` | **A result has been committed and is ready to harvest.** | set by the submit path |
| `_IsTransition_k__BackingField` | Show/hide animation in progress | transition anim |
| `_CurrentIndex_k__BackingField` | Currently-focused button index | selection |
| `_animationState_k__BackingField` | anim phase (2 = shown/idle, set in `BUIWazaList.OnShow`) | OnShow |

`BUIActionList` adds (dump.cs L464338–464347): `isButtonAction @0xA3` (the **re-entrancy latch** —
"a button press is being processed this frame"), `_IsReturnable_k__BackingField @0xAC`,
`_Result_k__BackingField : BtlAction @0xB0` (externals static_assert `0xA0` header-relative).
`BUIWazaList._Result : int @0x12C` and `._wazaCount : int @0x118`. `BUITargetSelect._Result :
BtlPokePos @0x80`.

**The contract (how the UI knows a control is focused/ready, and how a choice is committed):**
- *Focused/ready for input* ⇔ `_IsFocus == true && isButtonAction == false` (action list), and for
  waza: a valid `_CurrentIndex` in `[0, _wazaCount)`.
- *A choice is committed* ⇔ the submit path sets `_IsValid = true` and writes `_Result`. The engine's
  `_Wait` poll then reads `_IsValid`/`_Result` and advances.

### 2.2 The exact sequence

```
                 engine                                    Madrid UI (per frame)
  BTL_CLIENT SubProc_UI_SelectAction
        │
        ▼
  CMD_UI_SelectAction_Start(param, dest)  ─────────────►  [REPLACE 0x01e75c40]
                                                            _actionList->Initialize(param)
                                                            _wazaList->Initialize(pActPoke,pokeIndex,dest)
                                                              └─ default-selects move 0 (SelectWazaButton)
                                                            SwitchShowActionList(true,…)  [0x1E763F0]
                                                              → action list + waza list shown, focused
        │
        │ each frame:
        ▼
  CMD_UI_SelectAction_Wait()  ────────────────────────►   [REPLACE 0x01e764a0]
     returns BTL_ACTION_NULL while                          ── reads _actionList._IsValid / _wazaList._IsValid
     (!actionList._IsValid && !wazaList._IsValid)           ── if neither valid → return BTL_ACTION_NULL
                                                            ── else switch(_actionList._Result):
                                                                 FIGHT  → wazaList.SetInvalid(); hide; return FIGHT
                                                                 ESCAPE → hide; return ESCAPE
                                                                 default(Pokemon/Bag) → hide; return Result

  ── meanwhile, BUIActionList.OnUpdate [REPLACE 0x01e8bdb0] runs every frame and IS the input: ──

   if (!_IsFocus) return;                 ← not our turn
   if (isButtonAction) return;            ← already committed this turn (re-entrancy gate)
   if (NetworkManager error dialog) return;
   if (auto_battle::TryDriveActionList(this)) return;   ← AUTO-BATTLE SEAM (§3)

   // --- MOVE (waza) selection: stick directions pick the move ---
   StickUp    → SelectWazaButton(wazaList, 0, true)   (if _wazaCount>0)
   StickRight → SelectWazaButton(wazaList, 1, true)   (if _wazaCount>1)
   StickDown  → SelectWazaButton(wazaList, 2, true)   (if _wazaCount>2)
   StickLeft  → SelectWazaButton(wazaList, 3, true)   (if _wazaCount>3)
       (SelectWazaButton = highlight + invoke _onSelected + SE; does NOT commit)

   // --- ACTION buttons (D-pad) ---
   Left  → SubmitActionButton(this, 1)   Pokemon
   Right → SubmitActionButton(this, 2)   Bag
   Down  → SubmitActionButton(this, 3)   Run
   Up    → open Battle Situation (custom)
   B     → set isButtonAction; _IsValid=true; _Result=BTL_ACTION_ESCAPE  (if _IsReturnable)
   X     → wazaList.OnSubmitWazaDescription()
   Y     → cycle gimmick
   R     → OnSubmitPokeBall()

   // --- FIGHT commit (A) — the canonical action+move commit: ---
   A:
     if (wazaList._CurrentIndex in [0,_wazaCount)) {
        wazaList.OnSubmit();                     [0x1D2C6E0]  ← validates the chosen move
        if (wazaList._IsValid) {
            SubmitActionButton(this, 0);          ← presses the Fight action button
            return;
        }
     } else PlaySe(BEEP);
```

`SubmitActionButton(actionList, index)` (madrid L57–64) — the action commit primitive:
```c
if (_IsFocus && !isButtonAction) {
    isButtonAction       = true;                 // latch: one commit per turn
    _CurrentIndex        = index;                // 0=Fight 1=Pokemon 2=Bag 3=Run
    _IsValid             = actionButtons[index]->Submit();   // BUIActionSelectButton.Submit() → bool
}
```
`BUIActionSelectButton.Submit()` is `BUIButtonBase<T>.Submit()` (dump.cs L464081, **Slot 21**,
generic-instance RVA `0x21D47F0`) — it invokes the button's `_onSubmit` action and returns whether
the press was accepted. The action button indices match the native enum `BUIActionList.ActionButtonType`
(dump.cs L464426): **Fight=0, Pokemon=1, Bag=2, Escape=3**, Return=4, Safari…=5–8.

`SelectWazaButton(wazaList, index, playSe)` (madrid L66–91) — the move *highlight* primitive (NOT a
commit): sets `_CurrentIndex`, toggles each `BUIWazaButton._isSelected/_state`, invokes
`_onSelected`, recolors, plays SE. It is gated by `if (!wazaList._IsValid)` so it won't re-select
after a commit.

### 2.3 The target stage (doubles)

After `CMD_UI_SelectAction_Wait` returns `FIGHT`, the engine's `selact_Fight` sequence runs
`SELECT_WAZA → CHECK_WAZA_TARGET → SELECT_TARGET → DONE` (auto_battle.h L17–18). When a move needs a
target it runs `CMD_UI_SelectTarget_Start` (`0x1E76B90`) → shows `BUITargetSelect`, then polls
`CMD_UI_SelectTarget_Wait` (`0x1E76BD0`). `BUITargetSelect` runs on its **native** `OnUpdate`
(`0x1D296D0`): D-pad moves the cursor (`SetFocus`/`PreparaNextH/V`), A → private `OnSubmit`
(`0x1D29DF0`) which writes `_Result : BtlPokePos` and sets `_IsValid`; B → `OnCancel` (`0x1D29BE0`)
writes `_Result = POS_NULL` + `_IsValid`, which the Madrid `CMD_UI_SelectWaza_Wait` (L715–729)
detects and cancels back to the action list via `_wazaList.OnCancel()`.

**End-to-end commit path:**
`action focused → pick move (SelectWazaButton) → A → wazaList.OnSubmit() (validates) → SubmitActionButton(_,0)
(Fight, sets _IsValid+_Result=FIGHT) → engine harvests FIGHT in _Wait → [doubles] BUITargetSelect.OnSubmit
(sets _Result=pos+_IsValid) → engine harvests target → turn committed.`

---

## 3. Submit / ready / coroutine contract

### 3.1 Synchronous vs async — the verdict

**Submitting a button is SYNCHRONOUS at the controller level, harvested asynchronously by the
engine's poll loop.** Concretely:

- `BUIWazaList.OnSubmit()` (`0x1D2C6E0`), `BUIActionSelectButton.Submit()` (`0x21D47F0`),
  `SubmitActionButton(...)`, and `BUITargetSelect.OnSubmit()` (`0x1D29DF0`) are **ordinary
  blocking method calls.** They return on the same frame and their only externally-visible effect
  is *flag mutation* (`_IsValid = true`, `_Result = …`, `isButtonAction = true`). There is no
  awaited Task/coroutine inside the commit itself.
- The **engine** is the async half: `CMD_UI_SelectAction_Wait` / `CMD_UI_SelectTarget_Wait` are
  called **once per frame** by `BTL_CLIENT` and return `BTL_ACTION_NULL` / pending until the flags
  say a result exists. So a commit you perform on frame *N* is consumed by the engine on frame *N*
  or *N+1* when it next polls. You do **not** call the `_Wait` methods yourself and you do not
  await anything — you set flags and let the existing poll pick them up.
- The only true coroutines in this path are presentational: `SwitchActionListCoroutine`
  (`MoveNext` REPLACE at `0x01e7efe0`) drives the show/hide animation of the action+waza canvases;
  `MessageWindowCoroutine` (native-ui.md) owns message ticking. These are show/hide tweening, not
  the action result. `ExecuteActionButton`/`ExecuteWazaButton`/`SelectActionListButton` (the
  `IEnumerator` helpers at `0x1E7BEB0 / 0x1E7BF70 / 0x1E7BDE0`) exist for `BUIAutoPilot` (§4.4) but
  the Madrid manual path does **not** use them — it sets flags directly.

### 3.2 The ready-gating that prevents re-entrancy

Three independent latches keep a commit one-shot and prevent double-submission / sequence desync:

1. **`_IsFocus`** — only the focused control acts. `OnUpdate` bails immediately if `!_IsFocus`.
2. **`isButtonAction`** (action list) — set `true` the instant any action button is submitted (and
   in `B`/escape and situation-open paths). `OnUpdate` bails if it's already set. This is the
   per-frame/per-turn "I already pressed something" latch. It is reset by the engine when the next
   `SelectAction` turn opens (via `CMD_UI_SelectAction_Start` re-`Initialize`).
3. **`_IsValid`** — once a result is committed, `SelectWazaButton` is gated off (`if (!_IsValid)`)
   and `_Wait` will harvest+hide. `wazaList.SetInvalid()` (`0x1D2D030`) clears it for the FIGHT
   branch hand-off.

The whole driver therefore acts **only when the UI is already in a state that would accept the
equivalent manual press** — which is exactly why driving it programmatically is safe (§4).

---

## 4. How to drive the UI programmatically + safely

This is what auto_battle does (`features/auto_battle.cpp`), and the correct recipe for any future
UI-driver. The principle: **mirror a single legitimate press by calling the same primitives the
Madrid manual path calls, gated by the same flags — never poll, never loop, never await.**

### 4.1 Action + move (per turn), from inside the action-list frame

Hook the **top of** `BUIActionList.OnUpdate` (the Madrid REPLACE already calls
`auto_battle::TryDriveActionList(this)` at madrid L292, before pad polling). The driver:

```c
bool TryDriveActionList(BUIActionList* actionList) {              // auto_battle.cpp L96
    if (!s_autoBattleOn) return false;
    // ready-gate: only act when a manual press would be accepted this frame
    if (!actionList->_IsFocus || actionList->isButtonAction) return false;

    auto wazaList = BattleViewCore::get_Instance()->_UISystem->_wazaList;
    if (!wazaList || wazaList->_wazaCount <= 0) return false;     // no move surfaced → defer

    int idx = wazaList->_CurrentIndex;
    if (idx < 0 || idx >= wazaList->_wazaCount) { idx = 0; SelectWazaButton(wazaList, 0, false); }

    wazaList->OnSubmit();                                         // validate chosen move
    if (!wazaList->_IsValid) {                                    // rejected (e.g. 0 PP): try next once
        if (wazaList->_wazaCount > 1) {
            SelectWazaButton(wazaList, (idx+1) % wazaList->_wazaCount, false);
            wazaList->OnSubmit();
        }
        if (!wazaList->_IsValid) return false;                    // still bad → fall through to manual
    }
    SubmitActionButton(actionList, /*Fight=*/0);                  // commit Fight + chosen move
    return true;                                                  // OnUpdate returns; skips pad polling
}
```

Key safety properties, all derived from §3.2:
- **Ready-gate first** (`_IsFocus && !isButtonAction`): identical precondition to the manual A-press.
- **One-shot per decision**: `SubmitActionButton` sets `isButtonAction=true`, so the *next* frame's
  `TryDriveActionList` early-returns — you cannot double-submit a turn. The latch is cleared only
  when the engine opens the next `SelectAction`.
- **No new turns / no desync**: every mutation goes through the exact primitives the manual path
  uses; you add no state the engine didn't expect.
- **Graceful fallback**: if no move validates, return `false` and let the frame fall through (manual
  input still works; engine's Struggle/forced-action resolves if truly stuck).

### 4.2 Target (doubles), by trampolining the native picker

Because `BUITargetSelect.OnUpdate` is **native** (not Madrid-rewritten), driving target needs a
separate hook. auto_battle installs a **trampoline** on `BUITargetSelect.OnUpdate` (`0x1D296D0`):

```c
void Callback(BUITargetSelect* self, float dt) {                 // auto_battle.cpp L152
    if (!s_autoBattleOn) { Orig(self, dt); return; }
    if (self->_IsFocus && !self->_IsValid) {                     // focused, not yet committed
        callTargetSelectOnSubmit(self);                          // external<void>(0x1D29DF0) → private OnSubmit
        return;                                                  // commits the engine-default legal target
    }
    Orig(self, dt);                                              // still animating in → keep ticking, catch later
}
```
`OnSubmit` reads the **currently-focused** target, which the engine pre-focuses to a legal default
— so this commits a legal target without choosing illegally. Same one-shot gate: once `_IsValid`,
the branch is skipped.

### 4.3 The full safe recipe (summary)

1. Gate on the control's own ready flags (`_IsFocus`, `!isButtonAction`, `!_IsValid`, valid index in
   `[0,_wazaCount)`). Act **only** when a manual press would be accepted.
2. Highlight with `SelectWazaButton` (non-committing), validate with `OnSubmit`, then commit with
   `SubmitActionButton`/the native `OnSubmit`. Never set `_IsValid`/`_Result` by hand if a real
   submit method exists — use the method so its side effects (SE, `_onSubmit`) run.
3. Rely on the engine's existing per-frame `_Wait` poll to harvest — do not call `_Wait` or await.
4. The commit's own latch (`isButtonAction` / `_IsValid`) makes it one-shot; return immediately
   after committing so the manual pad path is skipped that frame.
5. Default OFF; when off, `TryDriveActionList` returns false and the target trampoline calls `Orig`
   — fully inert.

### 4.4 Why not BUIAutoPilot? [partly SPIKE]

The capture tutorial self-plays via `BUIAutoPilot` (`BattleViewUISystem._autoPilot @0x138`, TDI
9692): `BeginAutoPilot(AutoPilotMode mode, …)` (`0x1737060`) runs an `AutoPilotCommand[]` script
through `ExecuteAutoPilot()` (`0x17371A0`), whose commands press the same BUI buttons —
`ExecuteActionButton=3`, `ExecuteWazaButton=4`, etc. (enum dump.cs L474282). **But the only built
`AutoPilotMode` is `Capture=1` (None=0)** (dump.cs L474263) — there is **no Fight+move mode**, and
the command scripts are built internally (signatures-only in dump.cs, RVA-less bodies). So you
cannot ask `BUIAutoPilot` for a full attacking turn. auto_battle therefore drives the same button
layer directly for Fight+move+target. **[SPIKE]** whether a hand-built `AutoPilotCommand[]` +
`BeginAutoPilot` could be coerced into an attacking turn is unconfirmed (would need to reconstruct
the internal script format at runtime).

---

## 5. Why the current auto_battle froze (root-cause read) + correction

> Read grounded in §1–4. The code as written in `auto_battle.cpp` (HEAD 0c3cf3e) is structurally
> correct against the contract; the freeze is most plausibly a *target-stage / move-validity*
> interaction, and the spike notes in the headers describe an *earlier* design that was already
> removed. Items I cannot confirm without an in-game run are marked **[SPIKE]**.

**What it got right:** it hooks the correct seam (top of `BUIActionList.OnUpdate`), uses the same
primitives as manual input, and gates on `_IsFocus && !isButtonAction` — so it should not desync
the action stage. The old "route the player client through the AI" approach (player client has
`m_ai == null`) was already correctly diagnosed and removed (auto_battle.cpp L5–11).

**The likely freeze mechanisms (most → least probable):**

1. **Target-select trampoline submitting before focus is real → no progress, but no
   advance either.** `TryDriveActionList` commits FIGHT every eligible frame; in doubles the
   engine then opens `BUITargetSelect`. The trampoline commits on the first frame where
   `_IsFocus && !_IsValid`. If `_IsFocus` is briefly true while the picker has **no legal
   default focused** (or `OnSubmit` early-returns without setting `_IsValid` because the focused
   slot is invalid), the trampoline neither advances (`_IsValid` stays false) nor calls `Orig`
   meaningfully — the same eligible state recurs every frame and the turn never commits → **the
   battle appears frozen on the target picker.** **[SPIKE]** confirm `OnSubmit` always sets
   `_IsValid` from the engine-default focus; if it can no-op, the trampoline must fall through to
   `Orig` when `OnSubmit` fails to set `_IsValid`, and/or `SetFocus` a known-legal index first.

2. **Move never validates → `TryDriveActionList` returns false forever, action list waits for a
   pad that auto-mode never presses.** If `wazaList.OnSubmit()` leaves `_IsValid == false` for both
   index 0 and index 1 (e.g. all moves disabled/0-PP, or `_wazaCount` reports moves that
   `OnSubmit` rejects), the driver defers every frame and **no manual input arrives** (the player
   expects auto-mode to act) → the action list sits focused indefinitely. Manual UI still works,
   but to an observer "auto-battle froze." The current code only retries one alternate move;
   it should iterate all `_wazaCount` moves before deferring, and/or fall back to an explicit
   Struggle/escape. **[SPIKE]** confirm what `OnSubmit` requires to set `_IsValid` (target
   pre-check? PP? gimmick state?).

3. **Re-entrancy vs the FIGHT hand-off.** `CMD_UI_SelectAction_Wait`'s FIGHT branch calls
   `wazaList.SetInvalid()` then hides. If a frame ordering has `TryDriveActionList` run again after
   FIGHT is committed but before `isButtonAction` is observed cleared/set across the
   show-hide coroutine, a redundant `OnSubmit`/`SubmitActionButton` could fire. The `isButtonAction`
   latch should prevent this, but **[SPIKE]** the exact frame at which the latch is reset
   (re-`Initialize` in `CMD_UI_SelectAction_Start`) relative to the coroutine hide is unverified.

**Corrected approach (derived from §4):**
- In the target trampoline, **only treat the turn as handled when `OnSubmit` actually set
  `_IsValid`**; if it didn't, `SetFocus` a known-legal index (or call `Orig` to let the native
  cursor settle) and retry next frame — never return early on an un-committed state.
- In `TryDriveActionList`, **loop over all `_wazaCount` moves** (not just idx and idx+1) before
  deferring; if none validate, commit a deterministic fallback (Run, or let Struggle resolve)
  rather than silently deferring forever.
- Keep the one-shot latch discipline (`isButtonAction`, `_IsValid`) and the OFF-by-default inert
  paths exactly as they are.

---

## 6. RVA / offset quick reference (dump.cs-confirmed unless marked [SPIKE])

**Sub-controllers**
| Symbol | RVA | dump.cs |
|---|---|---|
| `BUIActionList.OnUpdate` (slot 8) | `0x1E8BDB0` | L464380 |
| `BUIActionList.Initialize` | `0x1E75E20` | L464374 |
| `BUIActionList.OnSubmit` (private) | `0x1E8C100` | L464401 |
| `BUIActionList.OnSubmitActionButton` | `0x1E8C590` | L464398 |
| `BUIActionList.OnSubmitPokeBall` | `0x1E8C1B0` | L464395 |
| `BUIActionList.ExecuteCurrentButton` | `0x1E7DBC0` | L464410 |
| `BUIWazaList.OnUpdate` (slot 8) | `0x1D2C490` | L465584 |
| `BUIWazaList.OnSubmit` (private) | `0x1D2C6E0` | L465611 |
| `BUIWazaList.OnCancel` | `0x1D2C870` | L465614 |
| `BUIWazaList.Initialize` | `0x1D2B800` | L465578 |
| `BUIWazaList.SetSelect` | `0x1D2CD10` | L465596 |
| `BUIWazaList.SetInvalid` | `0x1D2D030` | L465620 |
| `BUITargetSelect.OnUpdate` (slot 8) | `0x1D296D0` | L465283 |
| `BUITargetSelect.OnSubmit` (private) | `0x1D29DF0` | L465307 |
| `BUITargetSelect.OnCancel` | `0x1D29BE0` | L465310 |
| `BUITargetSelect.SetFocus` | `0x1D29D50` | L465289 |
| `BUITargetSelect.Initialize` | `0x1D28EE0` | L465280 |
| `BUIButtonBase<T>.Submit` (slot 21; ActionButton inst) | `0x21D47F0` | L464081 |

**BattleViewUISystem command methods**
| Symbol | RVA |
|---|---|
| `CMD_UI_SelectAction_Start` | `0x1E75C40` (madrid install offset; dump VA region) |
| `CMD_UI_SelectAction_Wait` | `0x1E764A0` |
| `CMD_UI_SelectAction_ForceQuit` | `0x1E76590` |
| `CMD_UI_SelectWaza_Start/Wait/End/ForceQuit` | `0x1E765A0 / 0x1E76AC0 / 0x1E76B40 / 0x1E76B70` |
| `CMD_UI_SelectTarget_Start/Wait/ForceQuit` | `0x1E76B90 / 0x1E76BD0 / 0x1E76C30` |
| `SwitchShowActionList` | `0x1E763F0` |
| `SwitchActionListCoroutine.MoveNext` (madrid) | `0x01E7EFE0` |
| `SelectActionListButton` / `ExecuteActionButton` / `ExecuteWazaButton` (IEnumerator) | `0x1E7BDE0 / 0x1E7BEB0 / 0x1E7BF70` |

**BUIAutoPilot**
| Symbol | RVA |
|---|---|
| `BeginAutoPilot` | `0x1737060` |
| `ExecuteAutoPilot` (IEnumerator) | `0x17371A0` |
| `AutoPilotMode` | None=0, Capture=1 (only) |
| `AutoPilotCommand` | None=0, WaitForStandbyAction=1, WaitForStandbyWaza=2, ExecuteActionButton=3, ExecuteWazaButton=4, … |

**Enums**
- `BUIActionList.ActionButtonType` (L464426): Fight=0, Pokemon=1, Bag=2, Escape=3, Return=4,
  SafariBall=5, SafariFood=6, SafariMud=7, SafariEscape=8.
- `BtlAction` results harvested by `_Wait`: `BTL_ACTION_NULL`, `BTL_ACTION_FIGHT`,
  `BTL_ACTION_ESCAPE` (others via default branch). `BtlPokePos.POS_NULL` = target cancel sentinel.

---

## 7. Open items needing an in-game spike (priority order)

1. **[SPIKE — top] `BUITargetSelect.OnSubmit` always commits a legal default?** Confirm that when
   the picker is focused, `OnSubmit` (`0x1D29DF0`) reliably sets `_IsValid` + a legal `_Result`
   from the engine-pre-focused target. If it can no-op (no legal focus yet), the auto target
   trampoline must fall through to `Orig` / `SetFocus` a legal index instead of returning early —
   this is the #1 freeze suspect (§5.1).
2. **[SPIKE] What does `BUIWazaList.OnSubmit` require to set `_IsValid`?** PP? a pre-resolved
   target? gimmick state? Needed to make the move-iteration fallback (§5.2) correct and to know
   whether "all moves rejected" can actually occur in normal play.
3. **[SPIKE] `isButtonAction` reset timing vs the show/hide coroutine.** Verify the frame at which
   `CMD_UI_SelectAction_Start` re-`Initialize` clears the latch, relative to
   `SwitchActionListCoroutine` hiding — to rule out the redundant-commit race (§5.3).
4. **[SPIKE] Single vs double battle target stage.** In singles, does `selact_Fight` skip
   `CMD_UI_SelectTarget` entirely (auto-target), so the target trampoline never fires? Confirm the
   driver works in both without the picker hooking unexpectedly.
5. **[SPIKE] Hand-built `BUIAutoPilot` attacking script?** Whether a runtime-constructed
   `AutoPilotCommand[]` (ExecuteActionButton/ExecuteWazaButton) + `BeginAutoPilot` could replace the
   direct button driving (cleaner, engine-blessed) — unconfirmed, command-script format is
   internal (§4.4).

## 8. Cross-references
- Primary reference (read in full): `build/Luminescent_ExLaunch/src/mod/features/ui/madrid_battle_ui.cpp`
- The driver this doc grounds: `build/Luminescent_ExLaunch/src/mod/features/auto_battle.{cpp,h}`
- Externals modeling these classes:
  `src/mod/externals/Dpr/Battle/View/UI/{BattleViewUICanvasBase,BUIActionList,BUIWazaList,BUITargetSelect,BUIActionSelectButton,BUIButtonBase}.h`,
  `.../Systems/BattleViewUISystem.h`, `.../BattleViewCore.h`
- Message window (separate subsystem, do not duplicate): `docs/codebase_docs/native-ui.md`
- ImGui debrief panel infra (the other UI spike): `src/mod/ui/debrief_panel.cpp`, `src/mod/ui/base/*`
- Symbol authority: `spike/work/lumi/il2cpp_out/dump.cs` (BUIActionList L464321, BUIWazaList L465520,
  BUITargetSelect L465241, BattleViewUISystem L472370, BUIAutoPilot L474195, BUIButtonBase L463923)
