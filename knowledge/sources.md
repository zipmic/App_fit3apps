# Sources studied

Clones live in `local/refs/` (git-ignored, never committed). Facts were taken from them; **no code was copied** into this repository.
Licences as found in each repository at the commit below; check them again before reusing anything.

| Source | Commit / date | Licence | Relevance | Reuse here |
|---|---|---|---|---|
| [yksen/fit3-toolkit](https://github.com/yksen/fit3-toolkit) (this repo) | `2c508687` 2026-12-14 | Apache-2.0 | **Authoritative**: `docs/`, `src/watch/ui.h`, `docs/symbols.csv`, `.f3x` format, hub, emulator | yes |
| [gustavollps/Fit3-Workbench](https://github.com/gustavollps/Fit3-Workbench) | `3d7d324e` 2026-12-13 | Apache-2.0 (NOTICE lists third parties: libsbc, Opus…) | 13 band apps built on a pinned toolkit (`c9ecea8a`): sensors (Level), steps, RTOS threads, music to BT earphones (A2DP via L2CAP), camera remote, tiles, notice store, yaffs free space, heap ceiling | facts; code reusable under Apache-2.0 with attribution, but its apps rely on a **modified hub** (image limit 128 KB) and private docs not in the snapshot |
| [Musicalista/fit3-toolkit-fork](https://github.com/Musicalista/fit3-toolkit-fork) | `2c702e4b` master; branch `claude/app-manager-bench` `9995f61` 2026-11-05 | Apache-2.0 | fork of the toolkit; the branch adds App Manager, a **Benchmark** (measured CPU, FPS, read speed on a watch), a **Game Boy emulator** (Peanut-GB, MIT), emoji keyboard | facts (benchmark numbers) |
| [Musicalista/freemyfit3](https://github.com/Musicalista/freemyfit3) | `434b158b` 2026-11-21 | **none** | J2ME launcher and Game Boy firmware builds, `.f3a` apps, web flasher theme (Portuguese) | facts only |
| [Musicalista/fit3-store-apps-games](https://github.com/Musicalista/fit3-store-apps-games) | `635b020b` 2026-11-21 | **none** (NOTICE.md, credits) | `.f3a` "light app" SDK (framebuffer API), 22 small games/apps, Fit3 Manager; **tested on a PC only** by its own account | ideas only; `.f3a` is incompatible with `.f3x` |
| [yuriyurin/fit3-flasher](https://github.com/yuriyurin/fit3-flasher) | `588454f4` 2026-09-30 | **none** | browser (Web Serial) flasher; package validation; carries a stock package | facts only (the toolkit already credits it); never redistribute firmware |
| [Astroisback/Fit3Free](https://github.com/Astroisback/Fit3Free) | `61dcd6c3` 2026-08-19 | **none found** | Android app: live HR over the standard BLE Heart Rate service; a GATT map of the watch | facts only |
| [satvikgosai/fitface-studio](https://github.com/satvikgosai/fitface-studio) | `3e680fb1` 2026-12-04 | MIT | watch-face editor; documents the Samsung Accessory route to `/system/OtaTransferAgent` and `/system/WatchfaceSerevice` | facts; MIT code reusable with notice |
| [lvgl/lvgl `release/v8.3`](https://github.com/lvgl/lvgl/tree/release/v8.3) | `fbb73d4b` 2026-06-03 | MIT | enums, struct semantics, widget behaviour. The firmware's exact 8.3.x minor and `lv_conf.h` are **unknown** | reference; never link LVGL into an app |
| [docs.lvgl.io/8.3](https://docs.lvgl.io/8.3/) | — | MIT | API docs (same caveat) | reference |
| [InfiniTimeOrg/InfiniTime](https://github.com/InfiniTimeOrg/InfiniTime) | `840348c7` 2026-11-23 | **GPL-3.0** | LVGL smartwatch apps (C++) | ideas only: GPL code must not enter this Apache repo |
| [espruino/BangleApps](https://github.com/espruino/BangleApps) | `5f84cf29` 2026-12-14 | MIT (repo); check each app | 846 small JavaScript apps | ideas and MIT logic, rewritten in C |

## Issues and pull requests of fit3-toolkit (read 2026-12-14)

| Item | State | What it adds | Evidence |
|---|---|---|---|
| [#2](https://github.com/yksen/fit3-toolkit/issues/2) Reading live heart rate in a native `.f3x` | open | `sensor_subscribe 0x2c0f036c`, `sensor_unsubscribe 0x2c0f03f0`, type **6** = BPM (s32 at +8), type 9 = raw HR; three internal addresses | HW-3P (tested on a watch, compared with another wearable); the maintainer checked all five addresses in Ghidra; no PR yet |
| [#3](https://github.com/yksen/fit3-toolkit/issues/3) First flash from the setup screen on Windows 11 | open | Windows notes, notice record fields (merged as #6), phone install route, BLE link | HW-3P (second watch) |
| [#5](https://github.com/yksen/fit3-toolkit/issues/5) Support R390XXU0AZE2 | open | newer watches ship **AZE2**; the setup-screen RFCOMM file read still works there; **no AZE2 support**, do not flash AZA3 on it | HW-3P (read-only test) |
| [#12](https://github.com/yksen/fit3-toolkit/pull/12) Installing from the phone with only the second-client patch | open PR | open the file service via `/system/OtaTransferAgent` (`01 03 06 04 <len> <name> 05 <size>`, `02`, then channel 29, `03`) | HW-3P |
| [#13](https://github.com/yksen/fit3-toolkit/pull/13) The BLE link | open PR | GATT service `0x1A1A`, frame format, `send_reply_frame` with a reserved `seq_id` (watch → phone without a notification), RAM-scan phone → watch workaround; 4 addresses | HW-3P / DISASM-3P |
| #14, #15, #16 | open | Android app requests (file explorer, app market, a pull bug) | — |
| #4, #1 | closed | keyboard period key; watch-face install stall (fixed by access mode 2) | HW |

Forks of fit3-toolkit (14 on 2026-12-14): all but two are unchanged mirrors. `Musicalista/fit3-toolkit-fork` (above) and `nogacohen583/fit3-hebrew-aze2`
(a Hebrew keyboard for **AZE2**, not AZA3) differ. Branches of the toolkit: `master`, `android-app`, dependabot branches.

## Conflicts between sources (keep in mind)

| Topic | fit3-toolkit | Other source |
|---|---|---|
| CPU core | Cortex-M4F (docs/details.md) | Workbench `watch/emu_startup.md`: the reset handler writes `MSPLIM`, an ARMv8-M register: an **M33-class** core. Thumb-2 M4 code runs on it either way. |
| `osDelay` | `os_delay_ms` veneer `0x2c2be4f8` (likely) | Workbench `rtos.h`: `osDelay` veneer `0x2c2be068`, unit "firmware dependent". Neither is for apps on the UI task. |
| Max image size | 32 KB (`f3x.MAX_IMAGE`, the hub's check) | Workbench raises it to 128 KB **with its own hub overlay**; such files are refused by the toolkit's hub. |
| Writable state | no `.data`/`.bss`, everything in `app_malloc` | Workbench Level/probe write through a `const volatile` array placed in `.rodata.mailbox` (writable only because the image is in RAM) so a sensor callback without user data can reach the app. A deliberate hack; see sensors.md. |
| Address list | README says all addresses used are in symbols.csv | `wm_set_current 0x2c224d30` (ui.h, hub.c) is missing from symbols.csv; added via `knowledge/sources/extra_symbols.csv`. |
