# Battery and time

## Time

| Function | Signature | Tier | Use |
|---|---|---|---|
| `lv_tick_get 0x2c288ef4` | `u32 lv_tick_get(void)` ms since boot (`rtos_ticks * 1000 >> 14`, 16384 Hz) | **HW** | the only time source the toolkit uses: durations, timeouts, debouncing, RNG seeding |
| `os_tick_count_raw 0x2c2be038` | 64-bit raw tick source | DISASM (likely) | not needed |
| `rtc_get_time 0x2c0cb8f4` | `void rtc_get_time(int out[9])` (36 bytes): `[1]` sec, `[2]` min, `[3]` hour, `[4]` day, `[5]` month, `[6]` year, `[7]` weekday | DISASM (likely) | **unverified**: the toolkit says the signature is unknown and does not use it; Workbench writes "no verified RTC call"; the mapping comes from Musicalista's `.f3a` loader (`RTC_GET`), which its author tested on a PC only |

`rtc_get_seconds 0x2c0cbac8` `u32(void)` (seconds, local time) is found by our disassembly and used by `apps/pomoprobe` ([background.md](background.md)); not yet seen on a watch.

**Wall-clock time is therefore not proven for apps yet.** If you need it, the path is: call `rtc_get_time` into a zero-filled 64-byte buffer (extra room against a larger struct) in the emulator,
then on a watch, and compare with the watch face; record the result (tier) in `knowledge/sources/extra_symbols.csv`. Until then, show durations (`fmt_dur` in ui.h), not clock times.

`lv_tick_get` restarts at 0 on every reboot; `u32` wraps after ~49.7 days. Workbench's tick-test app logs it to a file to detect reboots.

## Battery

| Function / data | What | Tier |
|---|---|---|
| `power_ctrl 0x2c0a9e24` | `(type, u32 *out, n)`: **type 1 reads the percent** (the `.f3a` loader clamps it to 0..100). Type 0 reads the gauge, 2/3 other fields, **4 = set, 5 = charger enable**, 9 = 3x retry | DISASM (verified); type 1 used by the `.f3a` loader (`BAT_GET`), PC-tested only by its author |
| `evt_battery_handler 0x2c0c6f60` | logs `EVT_SYSTEM_CHARGER status, percent, temp, vol` and stores them | DISASM |
| `battery_info_store 0x2c0eac3c` | store-B key `0x30` (36 bytes): `+0x13` flag, `+0x14`, `+0x18`, `+0x1c`, `+0x20` | DISASM |
| `battery_info_get_f14 0x2c0eacd8` | `+0x14` of that record, probably the percent | UNVERIFIED |

Safe use, if you need it: only `power_ctrl(1, &v, 1)` with `u32 v = 0` and the result clamped to 0..100, and only after testing it in the emulator. **Never call `power_ctrl` with any other type**
(class `caution` for type 1, `never` in spirit for the others: they set things and touch the charger).

No battery level over standard BLE (no `0x180F` service, Fit3Free).
