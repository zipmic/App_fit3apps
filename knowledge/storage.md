# Persistent storage

The watch's file system is **yaffs2 on NAND**. Apps may write **only under `/user/`** (the only place the clients we know write to); `/nand/system/` (fonts, images, language packs) can be read [HW].

## The file API (ui.h) [HW]

| Macro | Address | Signature | Returns |
|---|---|---|---|
| `f_open(path, mode)` | `0x2c0c575c` (`fs_fopen`) | `i32 f_open(const char *path, const char *mode)` with `"r"` or `"w"` | fd, `< 0` on error (`-2`: missing directory) |
| `f_read(fd, buf, n)` | `0x2c142dcc` | `i32 f_read(i32 fd, void *buf, u32 n)` | bytes read, `<= 0` at end or on error (loop: `blob_load`) |
| `f_write(fd, buf, n)` | `0x2c142ee0` | `i32 f_write(i32 fd, const void *buf, u32 n)` | bytes written |
| `f_close(fd)` | `0x2c142c24` | `u32 f_close(i32 fd)` | — |
| `mkdir_p(path)` | `0x2c1435e0` | `u32 mkdir_p(const char *path)` creates every missing directory; path ≤ 127 characters | 0 = ok |
| `blob_save(path, p, n)` / `blob_load(path, p, n)` | helpers | whole small struct in one file | `blob_load` returns 1 only if exactly `n` bytes were read |

Other file functions in the firmware [DISASM, unused by apps]: `fs_seek 0x2c1430c4`, `fs_file_size 0x2c143144`, `fs_stat 0x2c1432a8`, `fs_unlink 0x2c1430a4`, `fs_rename 0x2c1432c6` (hypothesis),
`fs_fsync` (hypothesis), `fs_copy_file`, `fs_mkdir`, `fs_opendir/readdir/closedir` (verified but the hub avoids them: never run by us), `fs_dir_exists`, `fs_dir_size`, `fs_free_kb` (hypothesis).
Workbench adds `yaffs_freespace 0x2c29b792` / `yaffs_totalspace 0x2c29b858` (`long long f(const char *path)`, read-only) [DISASM-3P].

**Never:** `fs_remove_tree 0x2c1437f0` (`rm -rf`), the raw `yaffs_*` functions, `fs_init`. The factory `FI^` commands (including `FORMAT`, `RM`) exist over Bluetooth: do not experiment.

## Rules (learned on a watch)

- **Write rarely and small.** 2 KB written after every tap restarted the watch (cause unknown); 128 bytes 3 s after the last change, plus once in `destroy`, did not [HW]. The toolkit apps' pattern:
  `dirty` flag + timestamp, flush from the timer after 3 s, flush in `destroy`.
- One small blob per app: `/user/<app>.sav` with a **magic number** (and version) at the start; validate ranges on load and fall back to defaults (every toolkit app does this).
- Reads are fast: the fork's benchmark measured **10.6 MB/s** sequential reads in 4 KB blocks (HW-3P). Large read-only data (maps, ROMs, music) is fine; large writes are not.
- Installed apps live in `/user/hub/a00.f3x .. a15.f3x`; the hub's order file is `/user/hub.ord`. Do not write there from an app.
- A factory reset erases `/user` content, including installed `.f3x` apps (PR #12, HW-3P).
- Per-file size limit 16 MiB claimed by Musicalista's tools (UNVERIFIED). Free space: query with `yaffs_freespace` (DISASM-3P) before big transfers.

## Settings store (KV)

`kv_read 0x2c0ea3c8 (key_off, buf, len, idx)` / `kv_write 0x2c0ea438`: records in a table at `0x20108a90`. **`len` must equal the record's size or the firmware asserts and restarts** [DISASM].
Known keys: `0x110` display (timeout `+4`, brightness `+8`, idle return `+0x14`), `0x248` vibration, `0xf8` double-press app, `0x9d4` World Clock enable (hypothesis). `kv_write` changes the user's settings
and is class `never` for apps; `kv_read` is `caution` (exact size required). Use your own file in `/user` for app settings.
