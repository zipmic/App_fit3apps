# Fit3 native app knowledge base

A local, searchable reference for writing `.f3x` apps for the **Samsung Galaxy Fit3 (SM-R390), firmware R390XXU0AZA3**, built on
[yksen/fit3-toolkit](https://github.com/yksen/fit3-toolkit) (this repository, the **authoritative source**). Other projects are references:
their facts are recorded with their source and evidence level, never merged into the toolkit's own files.

Compiled 2026-12-14 against toolkit commit `2c508687` (master). Rules for working here: [../CLAUDE.md](../CLAUDE.md).

## Pages

| # | Page | Covers |
|---|---|---|
| 1 | [functions.md](functions.md) / [functions.csv](functions.csv) | **every known firmware address**: signature, area, evidence tier, safety class, source, example (generated, 585 rows) |
| 2 | [lvgl.md](lvgl.md) | which LVGL 8.3 functions and widgets exist in the firmware, enums, styles, fonts, colours |
| 3 | [input.md](input.md) | touch, gestures, the side key |
| 4 | [timers-rendering.md](timers-rendering.md) | `lv_timer`, animations, redraw cost, frame rates |
| 5 | [sensors.md](sensors.md) | accelerometer, gyroscope, heart rate, steps |
| 6 | [vibration-display.md](vibration-display.md) | motor patterns, screen-on, brightness |
| 7 | [battery-time.md](battery-time.md) | battery level, `lv_tick_get`, the RTC |
| 7b | [background.md](background.md) | what runs with the screen off or after an app is closed; timestamps; the native Timer service (Pomodoro study) |
| 8 | [storage.md](storage.md) | files under `/user`, write limits, settings store |
| 9 | [bluetooth.md](bluetooth.md) | phone link, notifications/replies, BLE, RFCOMM file service, L2CAP |
| 10 | [platform-memory.md](platform-memory.md) | CPU, heaps, image limits, stack, performance numbers |
| 11 | [lifecycle.md](lifecycle.md) | `create` / `back` / `destroy`, the hub, the window manager |
| 12 | [f3x-pipeline.md](f3x-pipeline.md) | compile, validate, audit and install `.f3x` files (`tools/f3x.py`) |
| 13 | [emulator.md](emulator.md) | what `src/emu` can and cannot show; other simulators |
| 14 | [undocumented.md](undocumented.md) | capabilities found in the firmware but not yet usable or not yet proven |
| 15 | [porting.md](porting.md) | existing apps worth porting, with their licences |
| — | [sources.md](sources.md) | every repository, issue and PR studied: commit, licence, what may be reused |

## Evidence tiers

Every fact carries one of these marks (functions.csv column `tier`; inline as **[HW]** etc.):

| Tier | Meaning |
|---|---|
| **HW** | used by toolkit code that [docs/status.md](../docs/status.md) reports working on a real watch |
| **HW-3P** | reported working on a real watch by a third party (issue, PR, other repository); not reproduced by the toolkit |
| **EMU** | the real firmware code was run in the toolkit's emulator (`src/emu`) |
| **DISASM** | read in the disassembly (toolkit `symbols.csv`: `verified` or `likely`) |
| **DISASM-3P** | read in the disassembly by a third party |
| **UNVERIFIED** | hypothesis, guess, or a claim without evidence |

Safety classes (functions.csv column `safety`): `app`, `caution`, `hub-only`, `internal`, `research`, `never`, `data-read-only`. Only `app` functions are
known-good for apps; `never` functions are destructive, blocking or safety-critical (SOS, `rm -rf`, `osDelay` on the UI task, raw settings writes).

## Searching

PowerShell (built in):

```powershell
Select-String -Path knowledge\*.md -Pattern "battery"                       # any topic
Select-String -Path knowledge\functions.csv -Pattern "^0x2c0f036c"          # an address
Select-String -Path knowledge\functions.csv -Pattern ",HW,"                 # everything proven on a watch
Import-Csv knowledge\functions.csv | Where-Object { $_.area -eq "sensors" } | Format-Table address,name,tier,safety,signature
```

With ripgrep installed (`winget install BurntSushi.ripgrep.MSVC`): `rg -i "sensor" knowledge`.

`functions.csv` opens in any spreadsheet. Regenerate it after changing `docs/symbols.csv`, `src/watch/ui.h` or `knowledge/sources/extra_symbols.csv`:

```powershell
local\venv\Scripts\python -I tools\kb_build.py
```

## Golden rules (short form; full list in CLAUDE.md)

1. Addresses are for **R390XXU0AZA3 only** and come from `functions.csv`. Never guess one.
2. Prefer what `ui.h` already wraps (tier HW). Anything else: read its row, its evidence and its topic page first, and test on the PC before the watch.
3. Apps never flash, never write outside `/user/`, never touch the SOS key path, never block the UI task.
