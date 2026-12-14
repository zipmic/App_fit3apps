# Compile, validate and install `.f3x` apps

## One-time setup (Windows, as set up in this checkout on 2026-12-14)

| Piece | How | Check |
|---|---|---|
| ARM compiler | `winget install --id Arm.GnuArmEmbeddedToolchain -e` (Arm's official 14.2.Rel1; the toolkit also used 14.2.1 on Windows) | `tools/f3x.py doctor` finds it in `C:\Program Files (x86)\Arm GNU Toolchain arm-none-eabi\<ver>\bin` without PATH changes; or set `ARM_GNU_BIN` |
| Python packages | `python -m venv local/venv`, `local\venv\Scripts\pip install numpy pillow unicorn capstone` (`local/` is git-ignored) | `tools/f3x.py` re-runs itself with the venv if the current Python lacks numpy |
| Knowledge base | `local\venv\Scripts\python -I tools\kb_build.py` | `doctor` runs `kb_build.py --check` |

The toolkit's own scripts are meant to be run with `python -I` (isolated mode ignores user site-packages: use the venv's Python).

## Everyday commands

```powershell
python tools\f3x.py doctor                              # toolchain, Python, knowledge base, emulator image
python tools\f3x.py new stopwatch "Stopwatch"           # apps\stopwatch\stopwatch.c from tools\templates\app.c.tmpl
python tools\f3x.py build apps\stopwatch\stopwatch.c    # audit + compile + validate -> build\f3x\stopwatch.f3x
python tools\f3x.py build --all                         # apps\*\*.c and src\watch\apps\*.c
python tools\f3x.py audit apps\stopwatch\stopwatch.c    # just the address audit
python tools\f3x.py check build\f3x\stopwatch.f3x       # validate a file
```

Icon: put a 64 x 64 PNG with transparency as `icon.png` (or `<stem>.png`) next to the source; it is reduced to 15 colours + transparent. Without one, the drawn icon named like the file
(`counter`, `dice`, `tennis`, `mars`) or the hub icon is used. Name: from `APP_EXPORT`, or `--name` (1–23 printable ASCII characters).

## What `build` does

1. **Audit** (`tools/f3x.py`): preprocesses the source exactly as the builder will (`-DF3X_BUILD`, `src/watch` and the generated headers on the include path), collects every hex literal in the
   firmware ranges (`0x0c08….0x0c3f…`, `0x2c08….0x2c3f…`, RAM `0x2000….0x201f…`, `0x3c……`), and looks each up in `knowledge/functions.csv`:
   - unknown address → **error** ("never guess addresses"); a `never` function → **error**;
   - `hub-only` → warning; any tier other than HW → warning ("test in the emulator, then on the watch");
   - `--allow 0xADDR` accepts one unknown address after you checked it yourself; then record it in `knowledge/sources/extra_symbols.csv` and rerun `kb_build.py`.
2. **Compile and link** (`src/f3x/build_f3x.py` → `f3x.compile_app`): `arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os -Wall -Werror -ffreestanding -fno-builtin -fno-pic
   -fno-stack-protector -fno-exceptions -fno-tree-loop-distribute-patterns -ffunction-sections -fdata-sections -DF3X_BUILD`, then two links (at `0x40000000` and `0x50000000`). It refuses:
   any undefined symbol (libc, libgcc: e.g. `__aeabi_fmul` from float code), any `.data`/`.bss`, a missing `f3x_app`, link differences other than whole relocatable words, images over 32 KB.
3. **Pack**: 64-byte header (`F3X1`, version 1, firmware id `0xdf60a3cc`, sizes, CRC-32, name) + 2,112-byte icon + image + relocation list (LEB128 deltas of word offsets) — [docs/f3x.md](../docs/f3x.md).
4. **Validate**: `f3x.parse` of the written file (magic, version, flags, firmware, sizes, CRC, name, relocation bounds). Prints size, image use against 32 KB, relocations and the CRC.

Verified here (2026-12-14): `hello`, `counter`, `dice`, `mars`, `tennis` and a scaffolded app build and validate; `counter.f3x` is byte-identical in size to the README (3,586 B); a source with an invented
address and with `fs_remove_tree` is refused by the audit; float code is refused by the linker; a PNG icon is picked up.

## Installing (a separate, deliberate step: it writes to the watch)

Requirements: a watch on R390XXU0AZA3 flashed with a toolkit package that has the hub and the Bluetooth patches; the hub opened once (it creates `/user/hub`); the watch's address in `F3_ADDR`;
on Windows the watch **paired** with the PC and the phone's Bluetooth off (docs/howto.md, "On Windows").

```powershell
$env:F3_ADDR = "AA:BB:CC:DD:EE:FF"
python -I src\device\f3x_install.py list                         # the 16 slots, read-only
python -I src\device\f3x_install.py install build\f3x\myapp.f3x   # first free slot; same name = update in place; reads it back and compares
python -I src\device\f3x_install.py remove --slot 3              # or long-press the row in the hub
```

The app appears the next time the hub opens. A file the hub rejects (CRC, firmware id) gives a strong buzz and does not open. `tools/f3x.py` never installs.
Phone routes: the toolkit's Android app (Releases), or the `/system/OtaTransferAgent` route of PR #12.

## Not `.f3a`

Musicalista's `.f3a` (magic `F3A1`, framebuffer `tick()` API, its own loader in a patched firmware) is a different, incompatible format. Do not produce or install `.f3a` files with this pipeline.
