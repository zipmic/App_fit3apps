# Timers, animations and rendering

## Threads

All UI code (your `create`, event callbacks, timers, `back`, `destroy`) runs in **one task**, `thread_gui` (stack 0x3000 = 12 KB, priority 0x29, `gui_thread_def 0x2c2ef714`) [DISASM].
Anything slow you do there freezes the whole UI: no busy loops, no `osDelay`, no big file writes. Sensor callbacks run on **another** task (sensors.md).

## lv_timer [HW]

```c
s->timer = lv_timer_create(my_tick, 500, s);          /* period in ms, user data = your state */
static void my_tick(lv_timer_t *t) { State *s = (State *)timer_user_data(t); ... }
/* destroy: */ if (s->timer) lv_timer_del(s->timer); s->timer = 0;
```

- `timer_user_data(t)` reads `lv_timer_t.user_data` at `+12` [HW]. Delete every timer in `destroy`: the callback is code inside the app's block, which the hub frees after `destroy` returns.
- Timers are polled by `lv_timer_handler`; the real period is "at least" the value. Measure time with `lv_tick_get()` differences (ms, `rtos_ticks * 1000 >> 14`, 16384 Hz source) [HW].
  `u32` wraps after ~49.7 days: use `now - then` arithmetic, never `now > deadline`.
- Also present: `lv_timer_pause`, `lv_timer_resume`, `lv_timer_set_period`, `lv_timer_ready`, `lv_timer_set_repeat_count`, `lv_timer_reset` [DISASM likely; not used by any app yet].
- Patterns from the toolkit apps [HW]: one 500 ms timer per app for UI state; a 100 ms timer for short animations (dice flicker); "Sure?" confirmations that disarm after 2.5 s; a save 3 s after the last change.

## Animations

- The stock screen transitions belong to the window manager (`wm_open`'s 4th argument: 0 none, `0x14` back slide, `0xf` push from the right, others vertical) [EMU]. Apps get the push/back slide for free from the hub.
- `lv_anim_*` exists (init verified, start likely) but `lv_anim_t`'s layout depends on the unknown `lv_conf.h`: **untested for apps**. Animate with an `lv_timer` that moves objects (`lv_obj_set_pos`) or swaps images: proven and cheap.

## Rendering

- Display 256 x 402 RGB565, two full-frame buffers of `0x32400` bytes [DISASM]. LVGL redraws only invalidated areas: change only what changed (`set_txt`, toggle `FL_HIDDEN` instead of recreate).
- Measured on a watch by the Musicalista fork's benchmark (HW-3P, commit `932b529`): a 160 x 144 **2-bit indexed** `lv_img` redrawn as fast as LVGL draws it: **57.5 fps** at 1x, **28.2 fps** with `lv_img_set_zoom(384)`
  (240 x 216). Plan full-screen effects at 15–30 fps.
- A custom pixel surface = your buffer + an `lv_img_dsc_t` (`Icon` in ui.h: header word, data size, data pointer) + `lv_img_set_src` once + `lv_obj_invalidate(img)` per frame. 4-bit indexed images are
  decoded by LVGL's built-in decoder [EMU, HW for icons]; true-colour (`cf 4/5`) also works for stock-style icons (`cf 5`, RGB565 + alpha) [HW].
- `EV_DRAW_MAIN_END` (22) on an object fires after it is drawn: usable as a frame counter [HW-3P].
- No `lv_canvas`, no `lv_draw_*` wrappers are known: draw with boxes (`mk_box`, as dice.c draws dots) or into your own image buffer.
- The emulator renders with the firmware's own LVGL code (`src/emu/screenshot.py`) but draws filled children of rounded cards wrongly; check those on the watch.
