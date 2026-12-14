# CLAUDE.md: rules for developing Galaxy Fit3 apps in this repository

This is **yksen/fit3-toolkit** (Apache-2.0), the authoritative source for native Samsung Galaxy Fit3 (SM-R390) apps. The local knowledge base is [knowledge/README.md](knowledge/README.md); read the
relevant topic page before using any firmware function. Other repositories (`local/refs/`, git-ignored) are references, not compatible implementations.

## Hard rules

1. **Target: firmware R390XXU0AZA3 only.** Every address is valid for that build alone. AZE2 and other versions are unsupported.
2. **Never invent a firmware address.** Use only rows of `knowledge/functions.csv` (generated from `docs/symbols.csv`, `src/watch/ui.h` and `knowledge/sources/extra_symbols.csv`).
   A new address needs a source (disassembly reference, issue, PR) and goes into `extra_symbols.csv` with its tier first; then `python -I tools/kb_build.py`.
3. **Never flash, patch or modify the user's watch**, and never run anything that talks to it (`src/device/*`: `f3_flash.py`, `f3x_install.py install/remove`, `f3_pull.py`, `f3_stock.py`) unless the
   user asks for that exact action in this conversation. Building files on the PC (`tools/f3x.py`, `src/build_firmware.py` into `local/`) is fine.
4. **Produce `.f3x`, never `.f3a`.** Build with `python tools/f3x.py build <app.c>`; it audits addresses, compiles with the toolkit's builder and validates the file.
5. **Respect licences.** No Samsung firmware, fonts, images or packages in git (`local/` holds them). No code from GPL (InfiniTime) or unlicensed repositories (Musicalista store/freemyfit3,
   fit3-flasher, Fit3Free); facts only, credited in `knowledge/sources.md`. MIT/Apache code only with its notice. New source files carry `SPDX-License-Identifier: Apache-2.0`.
6. **Never call** functions of safety class `never` (`tools/f3x.py` refuses them): SOS paths, `fs_remove_tree`, `kv_write`, `set_language`, `msg_post`, `osDelay` on the UI task, the watchdog,
   factory `AT^`/`FI^` commands, `00AT^OTA_UPDATE`.

## How an app is written (follow src/watch/apps/counter.c, dice.c, mars.c, tennis.c, hello.c)

- C, freestanding: `#include "ui.h"`, no libc, no libgcc. No `float`/`double` (soft-float calls are refused), no 64-bit division, no struct copies or big `= {0}` that emit `memcpy`/`memset`
  (use `fill8` / `mcopy`).
- **No mutable globals** (no `.data`/`.bss`). All state in one `app_malloc` block, checked for 0 and zeroed. `static const` tables are fine.
- Export with `APP_EXPORT(id, "Name", 0, create, back, destroy)`; the name is 1–23 printable ASCII characters.
- `create(root)`: build children of `root` (do not change root's user data, flags or callbacks); return the state or 0.
- `back(state)`: return 1 only after closing your own overlay.
- `destroy(state)`: delete every timer, unsubscribe every callback, restore any system setting you changed (screen-off, brightness), flush the save file, `app_free`. **No LVGL calls**: widgets are already deleted.
- UI for 256 x 402: content 254 px wide (x 1..255), title `FT_SMALL` at y 8, cards radius 26, pills 52 px high at y 344, colours `C_*` from ui.h. `FT_HUGE` shows only digits and `:-/`;
  check every string's glyphs.
- Events: one callback per object family, `if (lv_event_get_code(e) != EV_CLICKED) return;`, compare targets with stored objects. Update labels through `set_txt`.
- Timers: `lv_timer_create(cb, ms, state)` + `timer_user_data(t)`; compute time from `lv_tick_get()` differences (wrap-safe `now - then`).
- Files: one small blob in `/user/<app>.sav` with a magic word; validate on load; write 3 s after the last change and in `destroy`, never per tap, never big.
- Vibration: `motor_once(1, 1)` for a tap, `motor_once(4, 1)` for done; always flag 1 (respects the user's setting).
- Everything runs on the GUI task (12 KB stack): no blocking, no busy waits, small locals. Sensor/Bluetooth callbacks run on other tasks: store numbers only there.

## Before calling anything not in ui.h

1. Find its row: `Select-String -Path knowledge\functions.csv -Pattern "<name or address>"` (or the Grep tool). Check `tier`, `safety`, `signature`, `evidence` and the topic page.
2. Prefer HW; HW-3P/EMU/DISASM need an emulator test (`knowledge/emulator.md`) and then a watch test **by the user**.
3. Where a third party checks guard words before calling (Workbench `fw_check`, `step_observe`), do the same.
4. Record what you learn (new tier, signature) in `knowledge/sources/extra_symbols.csv` and regenerate. Report outcomes honestly: "builds" ≠ "runs on the watch".

## Commands

```powershell
python tools\f3x.py doctor                     # toolchain, Python packages, knowledge base, emulator image
python tools\f3x.py new myapp "My App"         # scaffold apps\myapp\myapp.c
python tools\f3x.py build apps\myapp\myapp.c   # -> build\f3x\myapp.f3x (audit + build + validate)
python tools\f3x.py build --all
local\venv\Scripts\python -I tools\kb_build.py # regenerate knowledge\functions.csv / .md
python -I src\f3x\test_f3x_format.py           # format tests (no watch needed)
```

Toolchain: Arm GNU Toolchain 14.2.Rel1 (`winget install --id Arm.GnuArmEmbeddedToolchain -e`); Python venv in `local/venv` with numpy, Pillow, unicorn, capstone.
The toolkit's own scripts expect `python -I` (isolated): run them with the venv's Python, and with the toolchain's `bin` on PATH (`tools/f3x.py` finds it by itself; the toolkit scripts do not):
`$env:PATH = "C:\Program Files (x86)\Arm GNU Toolchain arm-none-eabi\14.2 rel1\bin;$env:PATH"`. On Git Bash prefix device commands with `MSYS_NO_PATHCONV=1` (paths like `/user/...`).

## Repository conventions

Commit subjects start with an area tag: `[watch]`, `[f3x]`, `[docs]`, `[knowledge]`, `[tools]`, `[android]`. Keep the toolkit's own files (`src/`, `docs/`) consistent with upstream; put new research in
`knowledge/` and new apps in `apps/<id>/`. Generated files (`knowledge/functions.*`) are rebuilt, never hand-edited.
