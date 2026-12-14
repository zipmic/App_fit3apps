# Bluetooth

Three separate pipes. Apps reach the phone only through the firmware's accessory protocol; the PC reaches the watch through the RFCOMM file service.

## 1. The file service (RFCOMM channel 29): PC/phone → watch files [HW]

SPP UUID `db764ac8-4b08-7f25-aafe-59d03c27bae3`, channel 29, plain ASCII commands (toolkit [docs/protocol.md](../docs/protocol.md)):

- write: `300` → `33bin,<path>,<len>` (`330`) → blocks of ≤ 39,600 bytes + CRC32 LE (`310` each) → `32` (`320`) → `34` (`340`). Writes only under `/user/`; the directory must exist.
- read: `061<path>\0` → `0x40` + BE size; `062` per block (+ sum checksum); a last `062` ends the export (always finish it).
- `00AT^OTA_UPDATE` installs a firmware package: **never from an app workflow, never by accident**. `AT^` / `FI^` factory commands include `FORMAT`, `RM`: do not experiment.
- Stock firmware accepts the service only on the setup screen; the toolkit's package patches make it always connectable (`0x2c233820`) and allow a second client (`0x2c227f7a`): anyone in range can then use it.
- From a phone without the "connectable" patch: open it through the Samsung Accessory profile `/system/OtaTransferAgent` (`01 03 06 04 <len> <name> 05 <size LE>`, then `02`; channel 29 directly, start with `30`; `320` is the success; `03` at the end) — PR #12, HW-3P.
- On **AZE2** watches the setup-screen read still works (issue #5, HW-3P); nothing else is supported there.

`src/device/f3x_install.py` uses exactly the write sequence for `/user/hub/aNN.f3x` [HW].

## 2. The phone link (BLE + Samsung accessory protocol)

- Galaxy Wearable talks BLE GATT service `0x1A1A`: the watch notifies on `797ae4e9-2e58-4fe8-b48d-b5c79599fb9b`, receives writes on `63e30bad-4206-4596-839f-e47cbf7a4b5d`. Frames: `L L` prefix (or 2-byte length + CRC),
  flags, `stream<<5|number`, service number twice (kinds 0/1), message, CRC16/ARC. Services: 7 notifications, 9 music, 11 settings, 15 cards, 30 files/update, 0x17 camera. **Not encrypted** (PR #13, HW-3P).
- Other GATT services: standard Heart Rate `0x180D` (public, unbonded), Device Information (stack-vendor defaults), `0xFD69`, a crypto handshake service, `1b7e8251…` (Fit3Free, HW-3P).

### From an app [mostly DISASM / HW-3P]

| What | How | Tier |
|---|---|---|
| is the phone connected? | `phone_linked 0x2c0e6ef4()` (0 = down) | DISASM (likely); called by kbd.c, which runs on a watch |
| read notifications | `notice_lookup 0x2c0ed1f8(buf, 1, group, index, &count)` with a buffer ≥ `0x600` bytes; record fields `+0x118` group, `+0x124` seq_id, `+0x128` key, `+0x1b8` title, `+0x25a` text, `+0x47c` app name, `+0x524` package | **HW** (toolkit kbd.c, details.md §8) |
| quick replies stored on the watch | `reply_count 0x2c0ec1bc()`, `reply_text 0x2c0ec194(buf, 1, i)` | DISASM (verified); not called by any app |
| send a reply to a notification | `send_reply_frame 0x2c112f58(seq_id, text, len)` → service 7 frame `8a 02 01 <seq_id> 0a <len> <text>` | **HW** (reply keyboard) |
| send text to *your own* phone app with no notification | `send_reply_frame` with a reserved `seq_id` (`0xFFFFFFFE`) | HW-3P (PR #13) |
| phone → app | no handler exists. Workaround: the phone writes a marked frame on unused service 25; the app scans the BT message heap `0x2011e2f4..0x2011ee00` and nearby heap for the marker | HW-3P, **a hack, not an API** |
| camera remote | `cam_launch 0x2c119b1c`, `cam_take 0x2c119b68`, `cam_close 0x2c119cb4`; replies on data topic 6 (`topic_subscribe 0x2c0cb698`) | DISASM-3P (Workbench Photo app) |
| queue a raw frame | `0x2c10cbcc(service, frame)` | DISASM: internal, do not call directly |

Rules: never answer the handshake (control frame `0x14`); never write on services 30 (update) or 11 (settings: reset, restart); only single small frames, a few per second (PR #13).

## 3. Classic Bluetooth audio (A2DP source) [DISASM-3P]

Workbench's Music app streams to Bluetooth earphones by calling the stack directly: `l2cap_open 0x2c25ff1c`, `l2cap_send_data 0x2c2607f4`, `l2cap_get_tx_mtu 0x2c25e00c`, `l2cap_close 0x2c25ff34`,
`call_func_in_bt_thread 0x2c2339e8`, `btm_conn_by_addr 0x2c258d54`, `btif_me_stop_sniff 0x2c264e50`, `btif_disconnect 0x2c26440c` (signatures in functions.csv). Its header says none of it had run on a band
when written, while its release ships the Music app; it also patches firmware (`music_native.c` hooks) and uses a resident thread. **Out of scope for a plain `.f3x`**; study only.

Good pattern from it: before calling any undocumented firmware function, compare its first 8 code bytes with known values (`fw_check`) and refuse to run on a mismatch.
