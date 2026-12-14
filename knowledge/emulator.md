# Emulators and simulators

## The toolkit's emulator (`src/emu`, authoritative)

Unicorn (Cortex-M4 Thumb) loads the **real main image** and calls its functions: LVGL, the window manager, the hub and your app run as they would on the watch, with Python stand-ins for the rest.
Details: [src/emu/README.md](../src/emu/README.md).

**Needs** your own stock package (`local/firmware/stock-aza3.bin`, SHA-256 `25e692ba…998a`, never committed) and a patched image built from it:

```powershell
python -I src\build_firmware.py local\firmware\stock-aza3.bin local\firmware\fit3-hubtest.bin --hub counter --no-native-transitions
python -I src\firmware\fwx.py local\firmware\fit3-hubtest.bin main local\re\main-hubtest.bin
local\venv\Scripts\python -I src\emu\test_f3x.py
```

Building a package only writes files on the PC; nothing is flashed. Without the image every emulator test prints `SKIP` (the state of this checkout on 2026-12-14).

| Can | Cannot |
|---|---|
| run the firmware's LVGL: create widgets, send events (`lv_event_send` CLICKED/PRESSED/LONG_PRESSED/GESTURE), read labels back | display timing, real touch, the RTOS, interrupts, `lv_timer_handler` (tests call your timer callback directly) |
| load an installed `.f3x` from a fake file system, relocate it, run it from the heap, check its frees (`test_f3x.py`) | the C start-up: `.data` of the firmware is not initialised (the harness installs the two lv_txt function pointers) |
| fake files (`rig.files`), record writes, motor and window-manager calls (`rig.calls`) | sensors, Bluetooth, battery, RTC: no hardware model; calls into unmapped code return 0 |
| render screenshots with the firmware's own drawing code (`screenshot.py`, needs the fonts pulled from your watch) | correct pictures of filled children of rounded cards (drawn black or missing) |
| bump-allocated heap filled with `0xA5` (uninitialised fields show up) | the real allocator's limits (it is in ROM) |

**How to test your own app** (pattern of `test_f3x.py` / `test_mars.py`): build it with `f3x.compile_app`, put the packed file at `r.files["/user/hub/a00.f3x"]`, `r.create()`, click its row, then
walk the widget tree (`r.children`, `r.alltext`), `r.click(obj)`, advance `r.tick` and call `r.timer_cb()`, `r.gesture(2)` for back, and check `r.freed` / `r.files` after close.

What a PASS means: "the firmware code does this on a fresh LVGL state". The look and anything timing-related are judged on the watch (docs/status.md).

## Other simulators (reference)

- **Fit3-Workbench** `scripts/watch-simulator` (Docker, `http://127.0.0.1:18765`): runs band apps with the firmware renderer and simulated services; needs the same stock image; built around Workbench's own hub and tiles. `watch/emu_startup.py` replays the boot-time RAM initialisation (fills `.data`, which the toolkit's emulator lacks).
- **Musicalista** `freemyfit3/fit3_emulator.html` and the store's `apps/host_game.c` host builds: for the `.f3a` framebuffer API only; not the firmware.
- **LVGL PC simulators** (SDL): useful to try layouts at 256 x 402 with LVGL 8.3, but they run upstream LVGL, not the firmware's build: fonts, available widgets and config differ.
