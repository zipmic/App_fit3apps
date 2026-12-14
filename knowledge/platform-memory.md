# Platform, memory and performance

## Platform

| Item | Value | Tier |
|---|---|---|
| Watch | Samsung Galaxy Fit3, SM-R390 | — |
| Firmware | **R390XXU0AZA3 only** (`F3X_FW = crc32("R390XXU0AZA3") = 0xdf60a3cc`; the hub refuses other ids). Newer units ship **R390XXU0AZE2**: unsupported (issue #5) | HW |
| SoC | BES1502x, Thumb-2. Toolkit: Cortex-M4F; Workbench: the reset code writes `MSPLIM`, so an ARMv8-M (M33-class) core. Build for `-mcpu=cortex-m4 -mthumb -mfloat-abi=soft`: it runs | HW (code runs) |
| Clock | about **193 MHz** (fork benchmark, 3-cycle loop) | HW-3P |
| OS | FreeRTOS + CMSIS-RTOS2 veneers into ROM; toolchain GCC + newlib | DISASM |
| UI | LVGL 8.3.x, one GUI task (12 KB stack) | DISASM |
| Display | 256 x 402 RGB565 touchscreen | HW |
| Main image | linked at `0x2c080000` (alias `0x0c080000`); 62,460 free bytes at `0x2c3a0524..0x2c3af920` hold the hub | HW |

## Memory

- **Two heaps** [DISASM]: `app_malloc` = `heap_malloc(2, size)` (the app heap; allocator in ROM), `lv_mem_alloc` = heap 3 (LVGL objects). Your widgets come from the LVGL heap, your state and the
  app's code block from the app heap.
- **Ceiling**: Workbench measured a single `app_malloc` block of **1,120 KiB working and 1,152 KiB resetting the band**; it budgets 1 MiB for all its allocations together (HW-3P). The fork's first benchmark
  asked for 4 MB at once and **the watch hung** (HW-3P). It is not known whether `app_malloc` returns 0 or asserts when out of memory: **always check for 0, and never probe the limit.**
  Keep apps well below ~256 KB unless you have a reason and a test.
- **No `.data`, no `.bss`, no writable globals**: the image is relocated per load; the builder refuses them. All state in one `app_malloc` block, zeroed with `fill8`.
- **Stack**: your code runs on the GUI task's 12 KB stack, shared with LVGL. Keep locals small (`char b[TXT_MAX]` is fine; no kilobyte arrays on the stack; no recursion).
- **No libc, no libgcc.** The builder fails on any undefined symbol. Traps:
  - `float`/`double` arithmetic → `__aeabi_f*` calls (soft-float). Use integers / fixed point.
  - 64-bit `/` and `%` → `__aeabi_uldivmod`. 32-bit divide is fine (hardware `udiv`).
  - Struct assignment, large `= {0}` initialisers or array copies may emit `memcpy`/`memset`: use `mcopy`/`fill8` from ui.h.
  - `static const` tables are fine (`.rodata`, relocated). Pointers in them are relocated too.
- **Image**: at most **32 KB** (`f3x.MAX_IMAGE`) and 8 KB of relocation list; 16 install slots; 2,112-byte icon. While the hub list is open it keeps 2.1 kB per installed app for icons;
  an app's code is loaded only when opened and freed after its `destroy` [HW]. Code runs from the heap without cache maintenance (verified 1.4–6 kB images; near-32 kB untested on a watch).

## Performance (fork benchmark on a watch, HW-3P, Musicalista fork commit `932b529`)

| Measure | Result |
|---|---|
| CPU | ~193 MHz |
| switch-dispatch interpreter | 9.8 M ops/s |
| sequential file read (4 KB blocks) | 10.6 MB/s |
| 160 x 144 2-bit `lv_img`, redraw loop | 57.5 fps (1x), 28.2 fps (`lv_img_set_zoom(384)`) |

Toolkit sizes for reference: counter 3,586 B, dice ~3.8 kB, tennis 6,181 B, hello 3,342 B (image 1,152 B).
