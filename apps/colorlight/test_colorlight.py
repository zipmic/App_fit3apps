# SPDX-License-Identifier: Apache-2.0
"""test_colorlight.py: Color Light as an installed .f3x in the Application Hub, on the real firmware code in the emulator (src/emu, knowledge/emulator.md).

    python3 -I src/build_firmware.py local/firmware/stock-aza3.bin local/firmware/fit3-hubtest.bin --hub counter --no-native-transitions
    python3 -I src/firmware/fwx.py local/firmware/fit3-hubtest.bin main local/re/main-hubtest.bin
    python3 -I tools/f3x.py build apps/colorlight/colorlight.c
    python3 -I apps/colorlight/test_colorlight.py

Checks the page, tap = next colour, hold = palette (the release is not a tap), back closes the palette first, picking a swatch, the rainbow, the screen-off flag (set on opening, given back after 10 min untouched and on closing), the name hiding,
the save 3 s after a change, destroy (state freed, file written) and the restore on reopen; brightness by dragging up/down: the stock helpers run for real, the display HAL entry and the
settings store (KV 0x110) are replaced by recorders, so the test sees the levels sent to the display and that the user's setting is written back unchanged on exit. Limits of the emulator: no real display, touch or timing; the timer is called by hand."""
import os, struct, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src", "emu"))
from rig import Rig as _Rig, A

IMG = os.path.join(ROOT, "local/re/main-hubtest.bin")
F3X = os.path.join(ROOT, "build/f3x/colorlight.f3x")
SAV = "/user/colorlight.sav"
PRESSED, PRESSING, LONG = 1, 2, 5
MAGIC = 0x4c4f4332
HAL_TABLE = 0x200f754c                                                        # the display HAL table; entry +0xc sets the brightness
USER_BRI = 130                                                                # the user's saved brightness in the fake settings store
NAMES = ["White", "Warm white", "Amber", "Yellow", "Lime", "Green", "Teal", "Cyan", "Ice blue", "Blue", "Purple", "Magenta", "Pink", "Red", "Night red", "Rainbow"]


class Rig(_Rig):
    def __init__(self):
        super().__init__(IMG); self.so = 0; self.so_log = []
        self.e.hook(0x2c224d60, self._so_set); self.e.hook(0x2c224d6c, lambda em: self.so)   # wm_set/get_screen_off_disabled
        self.hal = []; self.kvw = []; self.y = 200; self.kvbri = USER_BRI; self.hal_cur = 255
        fn = self.e.alloc(8); self.e.write_code(fn, b"\x70\x47\x70\x47"); self.e.hook(fn, lambda em: (self.hal.append(em.arg(0)), setattr(self, "hal_cur", em.arg(0))) and 0)   # bx lr, recorded
        self.e.w32(HAL_TABLE + 0xc, fn | 1)
        fg = self.e.alloc(8); self.e.write_code(fg, b"\x70\x47\x70\x47"); self.e.hook(fg, lambda em: self.hal_cur)   # HAL +0x10: the display's brightness now
        self.e.w32(HAL_TABLE + 0x10, fg | 1)
        self.e.hook(0x2c0ea3c8, self._kv_read); self.e.hook(0x2c0ea438, self._kv_write)
        self.e.hook(0x2c279310, self._point)                                   # lv_indev_get_point: the finger at (128, self.y)
        self.als_run = 0; self.als_log = []                                    # adaptive brightness: the sensor timer's running flag, stop / start calls
        self.e.hook(0x2c14de74, lambda em: self.als_run)
        self.e.hook(0x2c14deac, lambda em: (self.als_log.append("stop"), setattr(self, "als_run", 0)) and 0)
        self.e.hook(0x2c14df80, lambda em: (self.als_log.append("start"), setattr(self, "als_run", 1)) and 0)
    def _so_set(self, em): self.so = em.arg(0); self.so_log.append(em.arg(0)); return 0
    def _kv_read(self, em):
        rec = bytearray(28); rec[0] = 2 if getattr(self, "adaptive", 0) else 0; struct.pack_into("<I", rec, 8, self.kvbri); self.e.write(em.arg(1), bytes(rec)); return 0   # bit 1: Adaptive brightness
    def _kv_write(self, em):
        b = bytes(self.e.read(em.arg(1), em.arg(2))); self.kvw.append((em.arg(0), b))
        if em.arg(0) == 0x110: self.kvbri = struct.unpack_from("<I", b, 8)[0]                # the settings store keeps it: the firmware's glide reads it back
        return 0
    def kvb(self): return [struct.unpack_from("<I", b, 8)[0] for k, b in self.kvw if k == 0x110]
    def glide(self, n):                                                         # the GUI task's brightness glide (0x2c1427d8), the real firmware code
        for _ in range(n): self.e.call(0x2c1427d8)
    def _point(self, em): self.e.w32(em.arg(1), 128); self.e.w32(em.arg(1) + 4, self.y); return 0
    def drag(self, o, ys):
        self.y = ys[0]; self.ev(o, PRESSED)
        for y in ys[1:]: self.y = y; self.ev(o, PRESSING)
        self.click(o)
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
    r.glide(1); ok("control: the glide moves a display at 255 towards the saved 130 (one step: 250)", r.hal == [250], r.hal); r.hal.clear(); r.hal_cur = 255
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
    ok("opening switches the screen-off check off (flag 1), having read the old value 0", r.so == 1 and r.so_log == [1], r.so_log)
    ok("first open: full brightness (one HAL call with 255), held as the saved setting while open (KV 255)", r.hal == [255] and r.kvb() == [255], (r.hal, r.kvw))
    r.hal.clear(); r.glide(20)
    ok("... the firmware's brightness glide leaves it alone (it moves the display towards the saved setting, now ours)", r.hal == [], r.hal)

    r.calls.clear(); r.ev(light, PRESSED); r.click(light)
    ok("a tap gives the next colour, a short buzz, and hides the hint", r.text(name) == "Warm white" and ("motor", 1, 1) in r.calls and r.hidden(hint), (r.text(name), r.calls))
    for _ in range(14): r.ev(light, PRESSED); r.click(light)
    ok("15 more taps... reach Rainbow", r.text(name) == "Rainbow", r.text(name))
    r.ev(light, PRESSED); r.click(light); ok("and wrap around to White", r.text(name) == "White", r.text(name))

    # the timer: the name hides after 1.5 s, the save after 3 s
    for _ in range(26): r.tick += 80; r.timer_cb()
    ok("the name hides after 1.5 s", r.hidden(name))
    for _ in range(20): r.tick += 80; r.timer_cb()
    ok("the colour is saved 3 s after the last change (magic, colour 0, brightness 10)", r.files.get(SAV) == struct.pack("<III", MAGIC, 0, 10), r.files.get(SAV))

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

    # brightness: drag on the light, 28 px a step (y grows downwards: finger down = darker), 10 levels 30..255; the release after a drag is not a tap
    bar = [k for k in r.children(light) if r.children(k) and not r.labels(k)][0]
    r.hal.clear(); r.kvw.clear(); r.calls.clear(); r.drag(light, [200, 215, 230, 256])
    ok("a drag down of 56 px: two steps darker (HAL 230, 205), 'Brightness' and the bar show", r.hal == [230, 205] and r.text(name) == "Brightness" and not r.hidden(name) and not r.hidden(bar), (r.hal, r.text(name), r.hidden(bar)))
    ok("... the release after the drag is not a tap (no colour change, no buzz); the setting follows the steps (KV 230, 205)", r.text(name) == "Brightness" and not any(c[0] == "motor" for c in r.calls) and r.kvb() == [230, 205], (r.text(name), r.calls, r.kvb()))
    r.hal.clear(); r.glide(20); ok("... and the glide keeps it at 205", r.hal == [] and r.hal_cur == 205, r.hal)
    def area(o):
        e.call(0x2c278d2c, root); return struct.unpack("<4i", bytes(e.read(o + 0x14, 16)))   # lv_obj_update_layout, then coords x1, y1, x2, y2
    fill = r.children(bar)[0]; bx1, by1, bx2, by2 = area(bar); fx1, fy1, fx2, fy2 = area(fill)
    ok("the bar is vertical (64 x 240, centred) and the fill grows from its bottom: level 8 = 192 px", (bx2 - bx1 + 1, by2 - by1 + 1) == (64, 240) and bx1 == 96 and fy2 == by2 and fy2 - fy1 + 1 == 192 and fx1 == bx1, ((bx1, by1, bx2, by2), (fx1, fy1, fx2, fy2)))
    ok("'Brightness' sits above the bar, not over it", area(name)[3] < by1, (area(name), by1))
    r.hal.clear(); r.drag(light, [300, 200])
    ok("a drag up of 100 px: brighter, stopping at the top (HAL 230, 255)", r.hal == [230, 255], r.hal)
    r.hal.clear(); r.drag(light, [0, 400])
    fx1, fy1, fx2, fy2 = area(fill); ok("at the bottom level the fill is 24 px, still at the bar's bottom", fy2 == by2 and fy2 - fy1 + 1 == 24, (fy1, fy2))
    ok("a long drag down: every level to the bottom, 30 last", r.hal == [230, 205, 180, 155, 130, 105, 80, 55, 30], r.hal)
    r.hal.clear(); r.drag(light, [200, 120, 0])
    ok("back up 200 px: 7 steps in one move (55 .. 205)", r.hal == [55, 80, 105, 130, 155, 180, 205], r.hal)
    r.hal.clear(); r.calls.clear(); r.drag(light, [200, 205])
    ok("a press that moves 5 px is still a tap: next colour (Night red -> Rainbow), buzz, no brightness change", r.text(name) == "Rainbow" and ("motor", 1, 1) in r.calls and not r.hal, (r.text(name), r.hal))
    ok("after a colour change the name is back in the middle (y 170)", area(name)[1] == 170, area(name))
    r.y = 200; r.ev(light, PRESSED); r.y = 260; r.ev(light, PRESSING); r.ev(light, LONG); r.click(light)
    ok("a slow drag that reaches the long-press time does not open the palette", r.hidden(ov) and r.text(name) == "Brightness", (r.hidden(ov), r.text(name)))
    for _ in range(20): r.tick += 80; r.timer_cb()
    ok("the name and the bar hide after 1.5 s", r.hidden(name) and r.hidden(bar))

    # 10 minutes untouched: the flag goes back to what it was; a touch sets it again
    r.so_log.clear(); r.tick += 10 * 60 * 1000 + 100; r.timer_cb()
    ok("10 min without a touch: the screen-off check is given back (0), the light stays", r.so_log == [0] and r.app_state() != 0, r.so_log)
    r.ev(light, PRESSED); ok("... the next touch switches it off again (1)", r.so_log == [0, 1], r.so_log)
    r.click(light)

    # leave before the 3 s save: destroy writes the file and frees the state
    r.ev(light, PRESSED); r.ev(light, LONG); r.click(light); r.click(r.children(rings[14])[0])
    st = r.app_state(); r.freed.clear(); nw = len(r.writes); r.hal.clear(); r.kvw.clear(); r.gesture(2)
    ok("closing gives the screen-off check back as found (0)", r.so == 0, r.so_log)
    ok("back with the palette closed leaves the app: state freed", r.root() is None and r.app_state() == 0 and st in r.freed, [hex(x) for x in r.freed])
    ok("destroy flushed the unsaved choice once (Night red = 14, brightness 6)", len(r.writes) == nw + 1 and r.files.get(SAV) == struct.pack("<III", MAGIC, 14, 6), r.files.get(SAV))
    rec = bytearray(28); struct.pack_into("<I", rec, 8, USER_BRI)
    ok("destroy put back the user's brightness: KV 0x110 written once with the value found (130), display set to it", r.kvw == [(0x110, bytes(rec))] and r.hal == [USER_BRI] and r.kvbri == USER_BRI, (r.kvw, r.hal))
    root, light, ov, name, hint, rings, close = open_app()
    ok("reopened, it restores Night red and brightness 6 (HAL 155)", r.text(name) == "Night red" and r.hal[-1] == 155, (r.text(name), r.hal))
    r.gesture(2)
    for bad in (b"junk", struct.pack("<III", MAGIC, 99, 5), struct.pack("<III", MAGIC, 3, 11), struct.pack("<III", MAGIC, 3, 0), struct.pack("<II", 0x4c4f4331, 3)):
        r.files[SAV] = bad; root, light, ov, name, hint, rings, close = open_app()
        ok("a damaged or old save file is ignored (White, full brightness)", r.text(name) == "White" and r.hal[-1] == 255, (bad, r.text(name), r.hal[-1:])); r.gesture(2)
    open_app(); st = r.app_state(); r.freed.clear(); r.hal.clear(); e.call(A["obj_del"], scr)
    ok("deleting the window with the app open frees its state and restores the brightness", st in r.freed and r.hal == [USER_BRI], ([hex(x) for x in r.freed], r.hal))
    ok("adaptive brightness off (the cases above): the sensor timer is never stopped or started", not r.als_log, r.als_log)

    # Adaptive brightness on: the light-sensor timer (stop/start/running replaced by recorders) must be stopped on opening, before our level, and started again on closing.
    r = Rig(); e = r.e; r.files["/user/hub/a00.f3x"] = open(F3X, "rb").read(); scr = r.create()   # a fresh hub: the window above was deleted
    r.adaptive = 1; r.als_run = 1
    root, light, ov, name, hint, rings, close = open_app()
    ok("adaptive on: opening stops the sensor timer once, then sets our level", r.als_log == ["stop"] and r.hal and r.hal[-1] == 255, (r.als_log, r.hal))
    r.als_log.clear(); r.hal.clear(); r.tick += 80; r.timer_cb()
    ok("... nothing more while it stays stopped", r.als_log == [] and r.hal == [], (r.als_log, r.hal))
    r.als_run = 1; r.tick += 80; r.timer_cb()
    ok("... restarted behind our back (a wake): the timer stops it again and puts our level back", r.als_log == ["stop"] and r.hal == [255], (r.als_log, r.hal))
    r.als_log.clear(); r.hal.clear(); r.gesture(2)
    ok("... closing: the user's brightness, then the sensor timer started again", r.hal == [USER_BRI] and r.als_log == ["start"] and r.als_run == 1, (r.hal, r.als_log))
    r.als_run = 0; r.als_log.clear(); open_app(); r.gesture(2)
    ok("adaptive on but its timer was not running: stopped (as the stock Flashlight does) and not started on closing", r.als_log == ["stop"], r.als_log)
    print("%d/%d passed" % (sum(res), len(res))); return 0 if all(res) else 1


sys.exit(main())
