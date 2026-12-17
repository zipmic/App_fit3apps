# Vibration motor and display

## Vibration

| Function | Signature | Tier | Notes |
|---|---|---|---|
| `motor_once` (`motor_once_ctrl 0x2c1423f8`) | `u32 motor_once(u32 pattern_id, i32 flag)` | **HW** | the one apps use. `flag != 0` respects the user's vibration setting (KV `0x248`): always pass 1 |
| `motor_cycle_ctrl 0x2c14245c` | `(id, flag)` starts a repeating pattern | DISASM | must be stopped with `motor_stop_ctrl`; untested by apps |
| `motor_count_ctrl 0x2c1424c0` | `(id, count?, flag)` | DISASM | argument meaning partly guessed |
| `motor_stop_ctrl 0x2c142524` | `(void)` | DISASM | 32 stock callers |

Pattern table `0x2c2e8b74`: 80 entries `{u16 id; u16 ms[41]}` [DISASM]. Known ids: **1** = one 80 ms pulse (taps), **4** = three 100 ms pulses (success / done), **5** = 100,100,250,
**8** = one 500 ms (used by SOS start). Others: ids 7..13, 17..21, 66.., 1009.. exist with unknown feel. A global inhibit flag (`0x2c0c0180`, meaning unknown) can block all motor calls.

Guidelines: id 1 for every tap that changes something, id 4 for a completed action or alarm, nothing for no-ops. Never vibrate from a sensor or Bluetooth callback (wrong task).

## Keeping the screen on

| Function | Effect | Tier |
|---|---|---|
| `wm_touch_keepalive 0x2c224f2c` `void(void)` | resets the screen-off timer, like a touch; call it from your timer while the user must see the screen | DISASM (28 stock callers); used by Workbench Level: HW-3P |
| `wm_set_screen_off_disabled 0x2c224d60` `void(int on)` | 1 = the firmware never blanks the screen (wrist, face-down, timeout) until set back to 0 | DISASM; Workbench Level: HW-3P |
| `wm_set_screen_timeout_s 0x2c224d3c` | sets the current timeout (wm+0xc0) | DISASM; changes system behaviour: caution |

If you disable screen-off, **always restore it in `destroy`** (and in every exit path): otherwise the watch drains its battery with the screen on.

**The keep-alive is not enough on the watch (2026-12-16).** Color Light called `wm_touch_keepalive` every second and its screen still went off shortly after the last touch (user
report). Why, from the disassembly: `wm_screen_off_check` turns the screen off when `tick - wm+0xb8` reaches `wm+0xc0` seconds, **or 4 s when `wm+0xb6` is set**, and the keep-alive
only refreshes `+0xb8` while `+0xb6 == 0`; `wm_notify_lcd 0x2c227510` sets `+0xb6` for some wake reasons (a short "glance" timeout). The check returns at once when `wm+0xe7` is set.
The stock Flashlight sets `wm_set_screen_timeout_s(300)` on opening and puts back `kv_display_timeout_get()` on closing (`0x2c1f0b5e`, `0x2c1f0cd0`).
Pattern now used by Color Light and Strobe: read `wm_get_screen_off_disabled 0x2c224d6c` on opening, `wm_set_screen_off_disabled(1)` while the light is needed, give the old value
back after 10 minutes without a touch (battery) and in `destroy`. Watch result pending.

## Brightness

| Function | Effect | Tier |
|---|---|---|
| `kv_display_brightness_get 0x2c0e4570` | reads the brightness setting (KV `0x110`, field `+8`) | DISASM (likely); signature not established |
| `kv_display_brightness_set 0x2c0e44c4` | **writes the persistent setting** then calls the display HAL; used by the stock Flashlight (`0x2c1f0446`) | DISASM (likely); class `caution` |

**Transient brightness (2026-12-15, own disassembly, apps/colorlight):** the stock Flashlight does not change the setting while it runs. It uses two small helpers:

| Function | Effect | Tier |
|---|---|---|
| `flashlight_brightness_apply 0x2c1f0454` `u32(u32 v)` | v 0..255 -> one of 10 levels `30 + 25*(n-1)`, passed to the display HAL entry `*(0x200f754c + 0xc)`; returns the level. No KV access | DISASM + EMU (`apps/colorlight/test_colorlight.py`) |
| `flashlight_brightness_restore 0x2c1f0446` `void(void)` | `kv_display_brightness_set(kv_display_brightness_get())`: the saved value back on the display; the KV record is written unchanged. The Flashlight's delete path calls it | DISASM + EMU |

`kv_display_brightness_set 0x2c0e44c4` is `void(u32 level)`: reads KV `0x110` (28 bytes), stores `level` at `+8`, writes the record, then calls the same HAL entry; `kv_display_brightness_get 0x2c0e4570`
returns `+8`. `0x2c0e4520` is the same set without the HAL call. Pattern for an app: `flashlight_brightness_apply` while open, `flashlight_brightness_restore` in `destroy` (Color Light does this).
Not yet known: whether the firmware re-applies the saved brightness when the screen wakes while an app is open.

### Adaptive brightness overrides an app's level

With **Adaptive brightness** on, a light-sensor timer sets the brightness from the room light (the sensor is an stk3aex ALS; the timer callback 0x2c1429c0 maps the reading to 10 levels
and applies a new one when it changes). It overrides `flashlight_brightness_apply`: on the watch Color Light got dimmer after a while (user report 2026-12-17). The stock Flashlight's
window handler (0x2c1f0b94) does this, and Color Light and Strobe now do the same [DISASM; emulator tests with the four functions replaced by recorders; watch test pending]:

| step | call |
|---|---|
| opening (window message 0 in the Flashlight) | if `kv_adaptive_brightness_get 0x2c0e4150` (KV 0x110 byte 0 bit 1): remember `adaptive_brightness_running 0x2c14de74`, then `adaptive_brightness_stop 0x2c14deac`; set your level after it |
| while open | if it runs again (a screen-on path starts it, 0x2c14b9c6), stop it again and re-apply your level |
| closing (message 1) | `flashlight_brightness_restore`, then `adaptive_brightness_start 0x2c14df80` if the setting is still on and it ran on opening |

**Stopping the sensor is not enough.** The window manager's tick on every GUI-task loop runs `brightness_glide_tick 0x2c1427d8`, which moves the display a step (diff / 30 + 1)
towards the sensor's level, or, with the sensor stopped, towards the saved setting (KV 0x110 +8). It skips only the stock Flashlight's window (id 0x23). So a level set with
`flashlight_brightness_apply` alone drifts back to the user's setting within a second or two outside the Flashlight (watch report 2026-12-17, "it still adjusts a little";
emulator run of the real code: 255 with the setting at 130 goes 250, 245, 241, ...). What Color Light and Strobe do now [EMU; watch test pending]: on opening read
`kv_display_brightness_get 0x2c0e4570` (before the sensor stop), set their level with `kv_display_brightness_set 0x2c0e44c4` (the setting and the display, so the glide's target
is theirs; only when the level changes, a KV write per step), and in destroy `kv_display_brightness_set(found value)`. A watch reset while such an app is open leaves its level as
the setting.

`adaptive_brightness_stop` writes the brightness of its stored level with `kv_display_brightness_set` (KV 0x110 +8) when it stops a running timer: the stock Flashlight causes the same write.

## Display facts

256 x 402, RGB565, two full-frame buffers (`0x32400` each); stock content 254 px wide. LCD on/off reach windows as event kinds 2/3 (`gui_lcd_event_handler 0x2c14b948`), not apps.
Screen-off policy: `wm_screen_off_check 0x2c225058` posts `0x503` after the timeout unless disabled [DISASM].
