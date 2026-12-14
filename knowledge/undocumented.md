# Potentially undocumented capabilities

Found in the firmware by the toolkit or third parties, **not wrapped in ui.h**, mostly not proven for apps. Each needs: emulator test → watch test → a row update in
`knowledge/sources/extra_symbols.csv` (or a PR to the toolkit's `docs/symbols.csv`). Ordered by usefulness × confidence.

| Capability | Entry point | Evidence | What is missing |
|---|---|---|---|
| **Heart rate (BPM)** | `sensor_subscribe(6, cb, 0)`, BPM `s32` at `evt+8` | HW-3P (issue #2) | does subscribing start the optical sensor by itself? rate? battery cost; the callback-to-state route |
| **Accelerometer / gyroscope** | `sensor_subscribe(0/1, …)`, `sensor_set_rate` | HW-3P (Workbench Level, probe) | axis sign of +x; rates other than 100 |
| **Step count** | `*(u32 *)(0x3ce7d1ec + 4)` after guards | DISASM-3P | a locked/synchronised read; daily reset time |
| **Wall-clock time** | `rtc_get_time 0x2c0cb8f4(int out[9])` | DISASM (likely) | any run at all; struct size; time zone |
| **Battery percent** | `power_ctrl(1, &v, 1)` | DISASM (verified) | a run from an app |
| **Keep screen on** | `wm_touch_keepalive 0x2c224f2c`, `wm_set_screen_off_disabled 0x2c224d60` | DISASM + HW-3P | — (usable with care, restore in destroy) |
| **Brightness** | `kv_display_brightness_get/set` | DISASM (likely) | a transient (non-persistent) setter; signatures |
| **Other vibration patterns** | `motor_once(id)` with ids 5, 7–13, 17–21, 66.., 1009.. | DISASM (table) | how each feels |
| **Phone link state / notifications / replies** | `phone_linked`, `notice_lookup`, `send_reply_frame` | HW (toolkit kbd.c) | — |
| **Watch → own phone app without a notification** | `send_reply_frame` with reserved `seq_id` | HW-3P (PR #13) | a phone app of your own to receive it |
| **Phone camera shutter** | `cam_launch/take/close` | DISASM-3P | a run |
| **Free space** | `yaffs_freespace("/user")` | DISASM-3P | a run; 64-bit return handling without libgcc |
| **Threads** | `osThreadNew 0x2c2bde08` | DISASM-3P (Workbench resident workers) | lifetime rules: a thread whose code is in a freed `.f3x` block crashes the watch |
| **Bluetooth audio (A2DP source)** | L2CAP functions | DISASM-3P (Workbench Music) | far beyond a plain `.f3x` (firmware hooks, resident engine) |
| **Stock UI builders** | `ui_card 0x2c1b7248`, `ui_menu_row 0x2c1b6cd8`, `create_radio_list_type_one 0x2c16b034`, `ui_page_dots 0x2c16b63c`, `app_create_label 0x2c16da40`, `text_id_get_string 0x2c2138cc` | DISASM (verified) | signatures; they may rely on stock state and language-pack fonts |
| **Stock images by ID** | `lv_img_set_src(img, "1278")` (decimal ID string, `/nand/system/image/*.res`) | HW for the firmware's own use | which IDs are which; Samsung's artwork stays on the watch (never extract into the repo) |
| **System language** | byte at `0x200fafe0` (0..68; en = 1) | DISASM | read-only use is plausible; never call `set_language` |
| **Logging** | `log_printf 0x2c2974f8(level, tag, 1, fmt, …)` | DISASM (verified) | where the log goes (`AT^` log commands?) |
| **Double press shortcut** | the user can assign the double press to the hub's entry | HW | per-app shortcut needs a window of its own |

## Never touch

SOS (`0x408`, `sos_key_handler`, `sos_srv_send_start`), `fs_remove_tree`, `kv_write`/`kvb_write`, `set_language`, `msg_post`, `power_ctrl` with types other than 1, the watchdog, `osDelay` on the UI task,
the factory `AT^`/`FI^` commands (`FORMAT`, `RM`), `00AT^OTA_UPDATE`, firmware patching, and anything under `/user/ota/`.
