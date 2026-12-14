# Sensors: accelerometer, gyroscope, heart rate, steps

The toolkit's own docs (details.md §9, status.md) still list heart rate and steps as **not known**. Everything on this page comes from third parties; none of it is in `ui.h` yet.
Treat it as **HW-3P at best** and verify in the emulator and on your own watch before you build on it.

## The sensor subscription API

| Address | Signature | Source | Tier |
|---|---|---|---|
| `0x2c0f036c` | `u32 sensor_subscribe(u32 type, void (*cb)(const u8 *evt), u32 zero)` | issue [#2](https://github.com/yksen/fit3-toolkit/issues/2) (maintainer checked the address in Ghidra); Workbench `level.c` | HW-3P |
| `0x2c0f03f0` | `u32 sensor_unsubscribe(u32 type, void (*cb)(const u8 *evt), u32 zero)` | same | HW-3P |
| `0x2c0f04a0` | `u32 sensor_set_rate(u32 type, u32 rate, u32 zero)`; 100 gave about 99 samples/s, so the unit looks like Hz | Workbench `sensor_probe.c`, `level.c` | HW-3P |
| `0x20109f08` | `volatile u32`: the sensor capability mask (read-only) | Workbench | HW-3P |
| `0x2c0f0260`, `0x2c0f0474`, `0x2c14408c` | internal: callback list, event dispatcher, Samsung's diagnostic callback | issue #2 | DISASM-3P: do not call |

Return values: not documented by either source (Workbench stores them as `rc` for display only).

### Event layout

The callback receives a pointer to an event record. `evt[0]` is the sensor type.

| Type | Meaning | Payload | Source |
|---|---|---|---|
| 0 | accelerometer | three IEEE-754 `float` at `+8`, `+12`, `+16` (x, y, z in m/s²; +y toward the top edge, +z out of the display, +x assumed right) | Workbench |
| 1 | gyroscope | three `float` at `+8`, `+12`, `+16` | Workbench `sensor_probe.c` |
| 6 | **heart rate, processed** | `s32` BPM at `+8` | issue #2 (compared with a second wearable: consistent) |
| 9 | raw heart-rate / PPG data | not a BPM value | issue #2 |

Other type numbers: unknown. Do not subscribe to unknown types.

### Rules for sensor callbacks (they run on the sensor-hub task, not the UI task)

1. **Store numbers only.** No LVGL calls, no file I/O, no allocation, no `motor_*` in the callback. Read the stored values from your `lv_timer` on the UI task.
2. **No floats in code.** The toolchain is soft-float and libgcc is refused: convert the IEEE bits with integer code (Workbench `sensor_probe.c` `milli()` does bits → thousandths).
3. **Reaching your state.** The callback gets no user pointer. Options, in order of preference:
   - one subscription per app instance and a pointer kept somewhere the callback can find without a global: **no proven method in the toolkit rules**;
   - Workbench's method: a `static const volatile u32 mailbox[]` placed in `.rodata.mailbox` and written through a cast. It works only because the `.f3x` image is loaded into RAM, it is shared by every
     instance, and it breaks the toolkit's "no writable globals" rule in spirit (the builder accepts it because it is `.rodata`). Use it only knowingly, keep it tiny, and protect reads with a sequence counter
     (odd while the callback writes, as `level.c` does).
4. **Unsubscribe in `destroy`** (same type, same callback) **before** `app_free`: after `destroy` the hub frees the code block that holds the callback. A callback left registered = a crash.
5. Lower the rate when you can (`sensor_set_rate`): every sample is a message and a callback. Workbench falls back to 100 if no sample arrives within 2 s at 10.
6. Heart rate needs the optical sensor running: when no other feature has turned it on, it is not known whether subscribing to type 6 alone starts a measurement (issue #2 does not say). Plan a "no reading yet" state.

## Steps [DISASM-3P]

Workbench `step_observe.h` (a read-only diagnostic, **not a synchronised API**):

- step record `0x3ce7d1ec`, count = `u32` at `+4`; topic word `0x200f7bc0` holds `0x3ce7d1ec` when the record is published;
- it first checks seven guard words in the image (listed in functions.csv), then requires the topic word and three equal reads.
- The count resets daily; nothing is written, locked or subscribed.

## Over Bluetooth, from the phone side (no watch code)

The watch exposes the standard **Heart Rate service `0x180D`** to anyone in range, unbonded: `0x2A37` notifications (~1/s while continuous HR or a workout runs; 8-bit BPM, contact bits, **no RR intervals**),
`0x2A38` body location, `0x2A39` control point (Fit3Free README, HW-3P). There is no standard battery service and no current-time service.

## Other sensors

Ambient light, barometer, temperature, SpO2, skin temperature: **nothing known.** Battery temperature reaches `evt_battery_handler` (battery-time.md).
