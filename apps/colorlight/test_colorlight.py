# SPDX-License-Identifier: Apache-2.0
"""test_colorlight.py: Color Light as an installed .f3x in the Application Hub, on the real firmware code in the emulator (src/emu, knowledge/emulator.md).

    python3 -I src/build_firmware.py local/firmware/stock-aza3.bin local/firmware/fit3-hubtest.bin --hub counter --no-native-transitions
    python3 -I src/firmware/fwx.py local/firmware/fit3-hubtest.bin main local/re/main-hubtest.bin
    python3 -I tools/f3x.py build apps/colorlight/colorlight.c
    python3 -I apps/colorlight/test_colorlight.py

Checks the page, tap = next colour, hold = palette (the release is not a tap), back closes the palette first, picking a swatch, the rainbow, the screen keep-alive, the name hiding,
the save 3 s after a change, destroy (state freed, file written) and the restore on reopen. Limits of the emulator: no real display, touch or timing; the timer is called by hand."""
import os, struct, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src", "emu"))
from rig import Rig as _Rig, A

IMG = os.path.join(ROOT, "local/re/main-hubtest.bin")
F3X = os.path.join(ROOT, "build/f3x/colorlight.f3x")
SAV = "/user/colorlight.sav"
PRESSED, LONG = 1, 5
NAMES = ["White", "Warm white", "Amber", "Yellow", "Lime", "Green", "Teal", "Cyan", "Ice blue", "Blue", "Purple", "Magenta", "Pink", "Red", "Night red", "Rainbow"]


class Rig(_Rig):
    def __init__(self):
        super().__init__(IMG); self.keep = 0
        self.e.hook(0x2c224f2c, self._keep)                                    # wm_touch_keepalive
    def _keep(self, em): self.keep += 1; return 0
    def create(self):
        scr = super().create(); self.list = self.children(scr)[1]; return scr
    def root(self): k = self.children(self.scr); return k[2] if len(k) > 2 else None
    def app_state(self): return self.e.u32(self.win + 16)
    def ev(self, o, code): self.e.call(A["event_send"], o, code, 0)


def main():
    for p in (IMG, F3X):
        if not os.path.exists(p): print("SKIP: need %s (see the docstring)" % os.path.relpath(p, ROOT)); return 0
    res = []; ok = lambda name, cond, obs="": (res.append(bool(cond)), print("%s %s %s" % ("PASS" if cond else "FAIL", name, "" if cond else obs)))
    r = Rig(); e = r.e; r.files["/user/hub/a00.f3x"] = open(F3X, "rb").read()
    scr = r.create(); rows = r.children(r.list)
    ok("the hub lists the installed app", [r.alltext(x) for x in rows] == [["Counter"], ["Color Light"]], [r.alltext(x) for x in rows])

    def open_app():
        r.click(r.children(r.list)[1]); root = r.root()
        light, ov = r.children(root)[:2]; name, hint = r.labels(light)
        rings = r.children(ov)[1:17]; close = r.children(ov)[17]
        return root, light, ov, name, hint, rings, close
    root, light, ov, name, hint, rings, close = open_app()
    ok("it opens: a full-screen light and a hidden palette", root is not None and r.app_state() != 0 and not r.hidden(light) and r.hidden(ov))
    ok("first open: White, with the hint", r.text(name) == "White" and not r.hidden(name) and not r.hidden(hint), (r.text(name), r.text(hint)))
    ok("the palette has 16 swatches, RGB and Close", len(rings) == 16 and "RGB" in r.alltext(ov) and "Close" in r.alltext(close), r.alltext(ov))
    ok("the screen keep-alive was called on open", r.keep >= 1, r.keep)

    r.calls.clear(); r.ev(light, PRESSED); r.click(light)
    ok("a tap gives the next colour, a short buzz, and hides the hint", r.text(name) == "Warm white" and ("motor", 1, 1) in r.calls and r.hidden(hint), (r.text(name), r.calls))
    for _ in range(14): r.ev(light, PRESSED); r.click(light)
    ok("15 more taps... reach Rainbow", r.text(name) == "Rainbow", r.text(name))
    r.ev(light, PRESSED); r.click(light); ok("and wrap around to White", r.text(name) == "White", r.text(name))

    # the timer: keep-alive once a second, the name hides after 1.5 s, the save after 3 s
    k0 = r.keep
    for _ in range(26): r.tick += 80; r.timer_cb()
    ok("the timer calls the keep-alive about once a second (2.08 s of ticks)", r.keep - k0 == 2, r.keep - k0)
    ok("the name hides after 1.5 s", r.hidden(name))
    for _ in range(20): r.tick += 80; r.timer_cb()
    ok("the colour is saved 3 s after the last change (magic, index 0)", r.files.get(SAV) == struct.pack("<II", 0x4c4f4331, 0), r.files.get(SAV))

    # hold: the palette; the release is not a tap; back closes the palette and stays in the app
    r.calls.clear(); r.ev(light, PRESSED); r.ev(light, LONG); r.click(light)
    ok("a hold opens the palette; the release after it does not change the colour", not r.hidden(ov) and r.text(name) == "White", (r.hidden(ov), r.text(name)))
    r.calls.clear(); r.gesture(2)
    ok("back closes the palette first, the app stays open", r.hidden(ov) and r.app_state() != 0 and not any(c[0] == "wm_open" for c in r.calls), r.calls)
    r.ev(light, PRESSED); r.ev(light, LONG); r.click(light); r.click(close)
    ok("Close closes the palette too", r.hidden(ov))

    # pick Red from the palette by tapping its inner swatch
    r.ev(light, PRESSED); r.ev(light, LONG); r.click(light)
    r.ev(r.children(rings[13])[0], PRESSED); r.click(r.children(rings[13])[0])
    ok("tapping the Red swatch picks Red and closes the palette", r.text(name) == "Red" and r.hidden(ov) and not r.hidden(name), (r.text(name), r.hidden(ov)))
    r.ev(light, PRESSED); r.ev(light, LONG); r.click(light); r.click(rings[15])
    ok("tapping the Rainbow ring picks Rainbow", r.text(name) == "Rainbow" and r.hidden(ov), r.text(name))
    for _ in range(30): r.tick += 80; r.timer_cb()
    ok("the rainbow runs on the timer without faults", r.app_state() != 0)
    r.ev(light, PRESSED); r.ev(light, LONG); r.click(light); r.click(r.children(rings[14])[0])
    ok("Night red picked", r.text(name) == "Night red", r.text(name))

    # leave before the 3 s save: destroy writes the file and frees the state
    st = r.app_state(); r.freed.clear(); nw = len(r.writes); r.gesture(2)
    ok("back with the palette closed leaves the app: state freed", r.root() is None and r.app_state() == 0 and st in r.freed, [hex(x) for x in r.freed])
    ok("destroy flushed the unsaved choice once (Night red = 14)", len(r.writes) == nw + 1 and r.files.get(SAV) == struct.pack("<II", 0x4c4f4331, 14), r.files.get(SAV))
    k0 = r.keep
    root, light, ov, name, hint, rings, close = open_app()
    ok("reopened, it restores Night red", r.text(name) == "Night red", r.text(name))
    r.gesture(2)
    for bad in (b"junk", struct.pack("<II", 0x4c4f4331, 99), struct.pack("<II", 0x12345678, 3)):
        r.files[SAV] = bad; root, light, ov, name, hint, rings, close = open_app()
        ok("a damaged save file is ignored (White)", r.text(name) == "White", (bad, r.text(name))); r.gesture(2)
    open_app(); st = r.app_state(); r.freed.clear(); e.call(A["obj_del"], scr)
    ok("deleting the window with the app open frees its state", st in r.freed, [hex(x) for x in r.freed])
    print("%d/%d passed" % (sum(res), len(res))); return 0 if all(res) else 1


sys.exit(main())
