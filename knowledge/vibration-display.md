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

If you disable screen-off, **always restore it in `destroy`** (and in every exit path): otherwise the watch drains its battery with the screen on. Prefer the keepalive.

## Brightness

| Function | Effect | Tier |
|---|---|---|
| `kv_display_brightness_get 0x2c0e4570` | reads the brightness setting (KV `0x110`, field `+8`) | DISASM (likely); signature not established |
| `kv_display_brightness_set 0x2c0e44c4` | **writes the persistent setting** then calls the display HAL; used by the stock Flashlight (`0x2c1f0446`) | DISASM (likely); class `caution` |

No transient (non-persistent) brightness call is known. Changing brightness from an app changes the user's setting: if you ever do it, read the old value first and restore it in `destroy`,
and verify the signature in the disassembly before the first call. The stock Flashlight window (`app_flashlight_init 0x2c1f090c`) is the reference to study.

## Display facts

256 x 402, RGB565, two full-frame buffers (`0x32400` each); stock content 254 px wide. LCD on/off reach windows as event kinds 2/3 (`gui_lcd_event_handler 0x2c14b948`), not apps.
Screen-off policy: `wm_screen_off_check 0x2c225058` posts `0x503` after the timeout unless disabled [DISASM].
