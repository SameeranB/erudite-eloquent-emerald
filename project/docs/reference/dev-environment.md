# Dev Environment — macOS Apple Silicon

Verified 2026-07-22 on macOS 26.3.1 / Apple Silicon. Full cold build succeeded.

## Prerequisites

1. `xcode-select --install`
2. `brew install libpng pkg-config coreutils mgba`
3. devkitARM: install `devkitpro-pacman-installer.pkg` from
   https://github.com/devkitPro/pacman/releases, then
   `sudo dkp-pacman -Sy && sudo dkp-pacman -S gba-dev devkitarm-rules`
4. In `~/.zshrc`:
   ```sh
   export DEVKITPRO=/opt/devkitpro
   export DEVKITARM=$DEVKITPRO/devkitARM
   ```

devkitARM 16.1.0 ships a **native arm64** `arm-none-eabi-gcc` — no Rosetta.
Common web advice claiming otherwise is stale.

**No base ROM is required.** There is no baserom reference in the Makefile;
the modern (`arm-none-eabi`) build is the only supported path. `make modern`
is an alias for `all`; `MODERN=1` is unconditional in this tree.

devkitARM is a convenience, not a hard requirement — CI
(`.github/workflows/build.yml`) uses plain `gcc-arm-none-eabi`, and
`make TOOLCHAIN=/path` accepts any arm-none-eabi toolchain.

## Build

```sh
make -j$(sysctl -n hw.ncpu)      # nproc does not exist on macOS
```

- Cold: ~17 min (plus ~5 min first `make tools`).
- Warm no-op: ~40 s — the link/gbafix/objcopy steps always re-run.
- Artifacts at repo root: `pokeemerald.gba`, `pokeemerald.elf`, `pokeemerald.map`.

Benign build noise: `libpng warning: bKGD: invalid index`,
`arm-none-eabi-ld: warning: LOAD segment with RWX permissions`.

## Run / play-test

```sh
make play          # build (incremental) + launch in mGBA — the normal loop
```

That is `project/tools/play.sh`; the Makefile `play` target just delegates to it, so
upstream rebase surface stays one line. Extra args pass through to mGBA when calling
the script directly: `./project/tools/play.sh --scale 3`.

Manual equivalent:

```sh
mgba pokeemerald.gba
```

Useful flags: `-t FILE` (boot into savestate), `--scale 3`, `-f` fullscreen,
`-g` (GDB stub on :2345, pairs with `make debug` which adds `-Og -g`).

**Quickstart** (`include/config/quickstart.h`, on by default): press **SELECT on
the title screen** to skip the intro straight into the game. Biggest play-test
accelerator in the tree; auto-disabled by `make release`. See
`docs/tutorials/quickstart.md`.

Iteration loop: quit mGBA → `make play` (~40 s) → it relaunches. Or keep mGBA open,
`make -j`, then File ▸ Reset and reload the ROM. Savestates (Shift+F1..F9 save / F1..F9 load) survive rebuilds as long as the
save layout is unchanged.

## Verify

`rom.sha1` is the **vanilla pokeemerald** matching-build hash and applies only to
`make compare` (`COMPARE=1`). It will never match this fork — do not use it as a
health check.

The real check is the battle test harness. **On macOS it needs GNU `stdbuf` on PATH**
or it dies with `execl stdbuf mgba-rom-test failed: No such file or directory` /
`No tests found.` — `tools/mgba-rom-test-hydra/main.c:698` calls `execlp("stdbuf", ...)`,
and Homebrew's coreutils installs it as `gstdbuf`, with the GNU-named copy tucked away
in a non-PATH dir. Fix by prepending that dir (add to `~/.zshrc` to make it permanent):

```sh
export PATH="/opt/homebrew/opt/coreutils/libexec/gnubin:$PATH"
```

Then:

```sh
make check -j$(sysctl -n hw.ncpu)
make check TESTS="Stun Spore"        # double quotes required
make pokeemerald-test.elf TESTS="X"  # ELF you can watch run in mGBA
```

Tests live in `test/` (`test/battle/**`). Docs:
`docs/tutorials/how_to_testing_system.md`. The runner uses
`tools/mgba-rom-test-hydra` + `tools/mgba/mgba-rom-test-mac` (Makefile:227-236
selects the `-mac` binary via `uname`; it is a universal binary with a native
arm64 slice).

## Controller

mGBA is linked against SDL2, so gamepads work — but macOS has to see the pad first.
Check with `ioreg -r -c IOHIDDevice -d 1 | grep -i product`; if the pad isn't listed,
it's a pairing problem, not an mGBA one.

- Xbox Series X|S and Xbox One S (or newer) pads pair over Bluetooth: hold the pair
  button by the USB port until the logo flashes fast, then System Settings ▸ Bluetooth.
- The original 2013 Xbox One pad has no Bluetooth and needs Microsoft's proprietary
  dongle, which has no macOS driver. Use it wired.
- Wired needs a *data* USB-C cable; charge-only cables enumerate nothing.

Once macOS lists it: mGBA ▸ Settings ▸ Controllers, pick the device, then click each
GBA button and press the matching pad button to bind.

## Pitfalls

- `nproc` → use `sysctl -n hw.ncpu`.
- Apple `make 3.81` + Apple clang are sufficient. No `gmake`/`gsed` needed;
  `SHA1` falls back to `shasum` (Makefile:260).
- `make agbcc` is **dead** (Makefile:338-343 errors out). Never use it.
- Don't `make clean` casually — cold builds are dominated by asset tools
  (`compresSmol`, `gbagfx`, `wav2agb`, `mid2agb`). Use `make tidy` /
  `tidymodern`, which drop objects but keep generated assets.
