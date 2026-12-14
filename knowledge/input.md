# Input: touch, gestures and the side key

## Touch [HW]

The stock chain (toolkit docs/details.md §5): panel interrupt → a task takes a mutex and reads the panel driver (`touch_panel_read 0x2c0a76d8`) → a 16-byte record into a ring (`touch_ring_push/pop`)
→ the LVGL input device polls it every 5 ms (`touch_read_cb 0x2c26a2a4`). **Use LVGL events, never the panel driver**: an older loader read the driver from the LVGL task without the mutex and its touch was flaky.

| What | How | Tier |
|---|---|---|
| tap | `LV_EVENT_CLICKED` (7) on a clickable object: `lv_obj_add_event_cb(o, cb, 0, state)`, then `if (lv_event_get_code(e) != EV_CLICKED) return;` | HW |
| press / long press | `EV_PRESSED` (1), `EV_LONG_PRESSED` (5). A real touch always starts with PRESSED; after a long press, ignore the CLICKED that follows the release (the hub keeps a flag) | HW (hub) |
| coordinates | `lv_indev_get_point(lv_indev_get_act(), &p)` (`0x2c279310`, `0x2c279240`); `p` is an `lv_point_t` of two **32-bit** ints (LARGE_COORD) | DISASM; toolkit §5 marks the touch section [watch] |
| drag vector | `lv_indev_get_vect` `0x2c279370` | DISASM (likely) |
| wait for release | `lv_indev_wait_release` `0x2c27938e` | DISASM (likely) |
| object under the finger | `lv_indev_get_obj_act` `0x2c2793c0` | DISASM (likely) |

Touch through LVGL is as responsive as in the stock apps [HW]. Hit areas: aim for ≥ 42 px (the toolkit's round buttons) and pills 52 px high; the screen is narrow (254 px usable).

## Gestures

- `LV_EVENT_GESTURE` (12) reaches the **screen**; the direction is `lv_indev_get_gesture_dir(lv_indev_get_act())`: 1 left, **2 right = back**, 4 up, 8 down [HW].
- **The hub owns the back gesture.** It calls your `back(state)`: return 1 if you used it (closed an overlay), 0 to leave the app. Then it calls `ui_gesture_consume()` [HW]. An app must not register its own
  back handling on the root, must not call `wm_open`, and must not call `ui_gesture_consume`.
- Other directions: in LVGL 8.3 gestures bubble to the parents while `LV_OBJ_FLAG_GESTURE_BUBBLE` (bit 15) is set, which is the default, so the screen sees them. A scrollable object takes drags first
  (LVGL picks a scroll object after 10 px, Workbench `tile_app.h`); keep your widgets non-scrollable if you want swipes. Left/up/down swipes reaching an app are untested by the toolkit: the hub
  handles only direction 2 and ignores the others, so an app would need its own `EV_GESTURE` callback on an object of its own [UNVERIFIED].
- The window manager can run its own swipe-back if the window answers query 7 with bit 1; the hub answers 0 to queries 6, 7, 9 so that the gesture comes to LVGL [HW].

## The side key (the only physical button)

Keys never go through LVGL. `thread_sidekey` (`sidekey_thread_loop 0x2c14e9a8`) posts messages: `0x400` down, `0x401` up, `0x402`, `0x404` (power-off menu), `0x406` short press, `0x407` double press,
`0x408` **emergency SOS**, `0x502` wake LCD. `wm_key_dispatch 0x2c225f2c` acts on them after asking the current window for its **key-policy mask** (query 8) [DISASM; behaviour HW].

- The hub answers `0x2c4` (the stock answer): short press → watch face, double press → the app the user chose, long press → power menu [HW].
- **Apps receive no key events** and must not try to: there is no supported way. Never hook `0x408` / `sos_key_handler 0x2c15ee70` (safety-critical; class `never`).
- The double press can open the hub (or a replaced window) if the user picks it in the watch's settings (KV `0xf8`, table of 14 windows at `0x2c315c6e`) [HW].

## Wrist / screen events

There is no callback to apps for screen off/on. The window gets `kind 2/3` (LCD off/on) from `gui_lcd_event_handler 0x2c14b948`; the hub does not forward it [DISASM].
Apps should compute elapsed time from `lv_tick_get()` deltas (as `tennis.c` does), not count timer ticks.
