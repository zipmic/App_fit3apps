# Background execution: can a `.f3x` keep time with the screen off or after it is closed?

Investigated for a Pomodoro app (2026-12-15), firmware R390XXU0AZA3. Sources: our disassembly of the main image (addresses below, rows in [functions.csv](functions.csv) from
`sources/extra_symbols.csv`), the emulator test [`apps/pomoprobe/test_pomoprobe.py`](../apps/pomoprobe/test_pomoprobe.py) (28 checks pass), and the test app
[`apps/pomoprobe/pomoprobe.c`](../apps/pomoprobe/pomoprobe.c) for the watch. Tiers: **DISASM** = read in the code, **EMU** = run in the emulator, **HW** = seen on a watch.
Nothing here has been run on a watch yet: the [watch tests](#watch-tests-to-do) decide.

## Short answer

- **An app's own code cannot run in the background.** It runs on the GUI task only while its window exists; closing the window (back, side key, another app, the idle return) runs `destroy`
  and the hub then **frees the code block** [DISASM hub.c, EMU]. Any callback still pointing into it would crash the watch, so `destroy` must remove all of them [EMU: poisoned-code check].
- **With the screen off, LVGL timers probably stop** [DISASM]: the GUI loop blocks on its message queue with no timeout when the LCD is off and no AOD window is active.
- **The clocks keep running** [DISASM, needs HW]: the native Timer itself stores its start from the RTOS tick and checks its end against the RTC, so both must advance while the watch sleeps.
- **Persistent timestamps work** [EMU]: save the start (`rtc_get_seconds`, and `lv_tick_get` as a fallback) and compute the rest on every timer call and on every open.
- **The firmware can ring for you** [DISASM]: the native Timer service (`timer_svc_add`) is checked by a service task, not by a window, so a timer added by an app should ring with the
  native alert and vibration after the app is closed and the screen is off. This is the only background path without firmware changes.

## Findings

### 1. The GUI task with the screen off [DISASM]

`lvgl_ui_task 0x2c14c1b0`, main loop at `0x2c14c346`. `gui_power_state 0x2010d0b0`: 0 = LCD on, 2 = LCD off.
- LCD on: `lv_timer_handler 0x2c28a46c` every pass (`0x2c14c38c`), then a queue wait.
- LCD off (`0x2c14c5d6`): if `0x2c224ae4()` (a byte at window manager `+0x1c`; its neighbour returns a window id from `+0x1e`: **an AOD window is active**) is 0, the loop logs and
  waits on its queue with timeout **-1 (forever)** (`0x2c14c6e6` → `0x2c14c608`). `lv_timer_handler` runs in that state only at `0x2c14c6a2`, and only when the AOD flag is set.
  So with the screen off **app timers do not run** until a message wakes the task; `gui_lcd_event_handler 0x2c14b948` runs `lv_timer_handler` on wake (toolkit evidence).
- The stock Stopwatch and Timer have AOD windows (`app_stopwatch_aod_init 0x2c1802ac`, `app_timer_aod_init`), which is how they keep drawing. An app has no AOD window.
- After LCD off the loop also calls `wm_idle_return_check 0x2c225e54`: after the user's "return to watch face" time (KV `0x110 +0x14` → `wm+0xc4` s) it goes back to the watch face when
  the window record's `+8` is non-zero. The hub's record copies World clock's words 2/3 (`0x0a`, `2`, docs/details.md), so **an app left open with the screen off is probably closed**
  after that time (destroy runs). Watch test 2 checks it.

### 2. `lv_tick_get` and the RTC [DISASM]

- `lv_tick_get 0x2c288ef4` = `os_tick_count_raw 0x2c2be038 * 1000 >> 14` (16384 Hz, 64-bit source, toolkit evidence). The native Timer service stamps its start with the same
  expression (`0x2c0ff484..0x2c0ff498`) and shows the remaining time from it, which only works if the raw tick keeps counting while the watch sleeps. **Likely, not proven.**
- `rtc_get_seconds 0x2c0cbac8` `u32(void)`: `rtc_get_time` into a 36-byte buffer, the zone offset from `0x2c0cb900`, converted by `0x2c0cba88`. The native Timer stores it as its begin
  time and compares it with `begin + duration` every service tick. Local time: it **jumps** when the user or the phone changes the time or the zone. `0x2c0cbb0c` is the same in ms (64-bit).
- `lv_tick_get` restarts at 0 on every reboot; the RTC does not.

### 3. The native Timer, Alarm and Stopwatch [DISASM]

- **Timer**: a service, not a window. `timer_svc_add 0x2c0ff44c(seconds)` → id: a 0x30-byte record (`+4` duration, `+8` begin RTC s, `+0xc` remaining, `+0x10` active, `+0x20` start ms),
  kept in a list with a mutex and in `/user/timer_data.txt` (`db_timer_file_write`, written by the service). It arms the service tick (`*(0x200f7450 + 0x10)(1)`).
  The check `0x2c0ff798` runs on that tick (service message handler `0x2c0c5258` → `0x2c0ff528`): when `rtc == begin + duration + 1` it calls `0x2c0e7a04(duration)` and posts event
  `0x18` (`0x2c0ebbfc`), which leads to the alert window (`app_timer_alert_*`) and the vibration; the tick is re-armed while a timer is active. A record found **after** that exact
  second takes another branch (logged, removed) — read from the code, not tested. The stock Timer window's Start is `0x2c1736de`: `timer_svc_add`, then `0x2c1da878(2)` (a refresh counter).
  Pause/resume `0x2c0ff4d4(id, flag)`. **Delete** `timer_svc_delete 0x2c0ff560(id)` → 1/0 and **look up** `timer_svc_get 0x2c0ff548(out48, id)` → index or -1, both used by the
  stock Timer window (`0x2c173754`, `0x2c173738`). `0x2c0ff4f8`, `0x2c0ff506` are not mapped.
- **Alarm**: also a service (`[ALARM_SVC]`, `[DB_ALARM]`, `/nand/user/app_alarm.txt`), minute resolution against the RTC (`alert_time`, `repeat_days`). Not suited to 25-minute
  countdowns and not mapped further.
- **Stopwatch**: a window with an AOD window (`app_stopwatch_init 0x2c181d10`, `app_stopwatch_aod_init 0x2c1802ac`); no service found.
- `osTimer*` (CMSIS) and FreeRTOS software timers exist, but their callbacks would point into the app's code: **not usable** from a `.f3x` (unloaded at close).

### 4. Destroy and unloading [DISASM hub.c, EMU]

The window is deleted → LVGL deletes the children → `LV_EVENT_DELETE` → the hub calls `destroy(state)` → the hub frees the code block. `test_pomoprobe.py` shows the firmware's own
`lv_timer_handler` calling the app's timer while it is open, then, after closing, overwrites the freed code with undefined instructions and runs `lv_timer_handler` again: no fault,
nothing vibrates. Every timer is deleted in `destroy`; nothing else is registered.

## What a Pomodoro app can do (no firmware change)

1. **Store the phase as timestamps** (`start_rtc`, `start_tick`, `duration`, phase) in `/user/<app>.sav`; never count down. Compute the rest on every timer call and on open.
2. **While open with the screen on**: an `lv_timer` updates the display and vibrates at the end (`motor_once(4, 1)`). With the screen off the end is noticed at the first timer call after
   waking (late, not lost) [EMU, needs HW]. The keep-alive (`wm_touch_keepalive`) can keep the screen on during a session if the user asks for it, never as a hidden default.
3. **For the end to ring when the app is closed or the screen is off**: add a native timer for the phase (`timer_svc_add(seconds)`) and remember its id. It rings with the stock alert
   (it says Timer, not Pomodoro), shows in the stock Timer app, and the user dismisses it there. Cancel it with `timer_svc_delete(id)` on pause, skip and reset, and when the app itself sees the end (the service rings one second later). [`apps/pomodoro`](../apps/pomodoro/pomodoro.c) does all of this (emulator: 30 checks).
4. **On reopen**: show the phase computed from the saved start; if it ended while closed, say so (the native alert, if used, has already rung).

## Watch tests (to do)

Install `build/f3x/pomoprobe.f3x` (an app file, no flashing). Each scenario starts with **Reset**, then **Start** (and **Native** where noted). Record the numbers on the screen.

| # | Scenario | Look for | Answers |
|---|---|---|---|
| 1 | App open, screen on, 60 s | 0:00, one strong buzz at 60 s; RTC left = Tick left all along | the RTC call works; the timer and vibration |
| 2 | App open, let the screen go off (wrist down / timeout) for ~2 min, wake | is the app still open? Max gap ≈ the time off (LVGL timers stopped) or ~0.3 s (they ran); did it buzz in the dark or on wake? RTC left vs Tick left | LVGL with LCD off; `lv_tick_get` in sleep; idle return |
| 3 | Start, short press of the side key (watch face), wait 20 s, reopen before the end | still counting from the saved start (e.g. 0:35), Closes +1 | destroy on leaving; timestamps across closing |
| 4 | Start, open another app (back to the hub, open Color Light), wait 20 s, reopen | as 3 | same through another app |
| 5 | Start, leave (3 or 4), wait > 60 s, reopen | 0:00, "Missed, ended … ago", no buzz while away (Buzz unchanged) | expiry while closed |
| 6 | Reset, Start + **Native**, leave the app, let the screen go off, wait | does the stock Timer alert ring and vibrate at 60 s? Then dismiss it | background alert without firmware changes |

Then write the results here and set the tiers in `sources/extra_symbols.csv` (`rtc_get_seconds`, `timer_svc_add`: HW when seen).
