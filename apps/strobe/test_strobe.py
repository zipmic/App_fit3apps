# SPDX-License-Identifier: Apache-2.0
"""test_strobe.py: Strobe as an installed .f3x in the hub, on the real firmware code in the emulator. Same set-up as apps/colorlight/test_colorlight.py (main-hubtest.bin,
build/f3x/strobe.f3x). Fake tick; the brightness helpers and the keep-alive are recorded. Checks the flash timing per speed, the colours, the speed and colour gestures, the
keep-alive only while flashing, the brightness restore and that nothing calls into the code after destroy."""
import os, struct, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src", "emu"))
from rig import Rig as _Rig, A
IMG = os.path.join(ROOT, "local/re/main-hubtest.bin"); F3X = os.path.join(ROOT, "build/f3x/strobe.f3x")
PRESSED, PRESSING, LONG = 1, 2, 5

class Rig(_Rig):
    def __init__(self):
        super().__init__(IMG); self.so = 0; self.so_log = []; self.bri = []; self.y = 200; self.lit = []
        self.e.hook(0x2c224d60, lambda em: (setattr(self, "so", em.arg(0)), self.so_log.append(em.arg(0))) and 0)
        self.e.hook(0x2c224d6c, lambda em: self.so)
        self.kv = 130                                                          # the user's saved brightness (KV 0x110 +8): get / set replaced by a recorder
        self.e.hook(0x2c0e4570, lambda em: self.kv)
        self.e.hook(0x2c0e44c4, lambda em: (self.bri.append(em.arg(0)), setattr(self, "kv", em.arg(0))) and 0)
        self.e.hook(0x2c279310, lambda em: (self.e.w32(em.arg(1), 128), self.e.w32(em.arg(1) + 4, self.y)) and 0)
        self.adaptive = 0; self.als_run = 0; self.als_log = []                    # adaptive brightness: the setting, the sensor timer's flag, stop / start calls
        self.e.hook(0x2c0e4150, lambda em: self.adaptive)
        self.e.hook(0x2c14de74, lambda em: self.als_run)
        self.e.hook(0x2c14deac, lambda em: (self.als_log.append("stop"), setattr(self, "als_run", 0)) and 0)
        self.e.hook(0x2c14df80, lambda em: (self.als_log.append("start"), setattr(self, "als_run", 1)) and 0)
        self.e.hook(0x2c27d53c, self._bg)                                     # set_bg_color: record the light's colour, then do nothing (the colour itself is not read back)
    def _bg(self, em):
        if getattr(self, "light", None) == em.arg(0): self.lit.append((self.tick, em.arg(1) & 0xffff))
        return 0
    def create(self):
        scr = super().create(); self.list = self.children(scr)[1]; return scr
    def root(self): k = self.children(self.scr); return k[2] if len(k) > 2 else None
    def app_state(self): return self.e.u32(self.win + 16)
    def ev(self, o, c): self.e.call(A["event_send"], o, c, 0)
    def run(self, ms):
        for _ in range(ms // 10): self.tick += 10; self.timer_cb()

def main():
    for p in (IMG, F3X):
        if not os.path.exists(p): print("SKIP: need", os.path.relpath(p, ROOT)); return 0
    res = []; ok = lambda n, c, o="": (res.append(bool(c)), print("%s %s %s" % ("PASS" if c else "FAIL", n, "" if c else o)))
    r = Rig(); e = r.e; r.files["/user/hub/a00.f3x"] = open(F3X, "rb").read(); scr = r.create()
    r.click(r.children(r.list)[1]); light = r.children(r.root())[0]; r.light = light
    T = lambda: r.alltext(r.root())
    ok("opens stopped: title, 5 Hz White, hints, the warning; full brightness", "5 Hz  White" in T() and any("photosensitive" in x for x in T()) and r.bri == [255], (T(), r.bri))
    tap = lambda: (r.ev(light, PRESSED), r.click(light))
    r.run(3000); ok("stopped: no flashing, screen-off untouched", not r.lit and r.so_log == [], (r.lit[:4], r.so_log))
    tap(); r.lit.clear(); r.run(2000)
    on = [t for t, c in r.lit if c != 0]; off = [t for t, c in r.lit if c == 0]
    ok("tap: 5 Hz = 10 flashes in 2 s (the 11th starts at exactly 2.00 s), white, each 50 ms (a quarter of 200 ms; the first 40, the timer runs every 10 ms)", len(on) == 11 and all(c == 0xffff for t, c in r.lit if c) and all(40 <= b - a <= 50 for a, b in zip(on, off)) and [b - a for a, b in zip(on, off)][1:] == [50] * 9, r.lit[:6])
    ok("... texts hidden while flashing, screen-off switched off once (1)", r.hidden(r.labels(light)[0]) and r.so_log == [1], r.so_log)
    r.y = 200; r.ev(light, PRESSED); r.y = 100; r.ev(light, PRESSING); r.click(light); r.lit.clear(); r.run(1000)
    on = [t for t, c in r.lit if c]
    ok("drag up 100 px: 3 steps faster, 8 Hz (8 flashes a second, 31 ms on)", len(on) == 8 and "8 Hz  White" in T(), (len(on), T()))
    r.y = 200; r.ev(light, PRESSED); r.y = 600; r.ev(light, PRESSING); r.click(light); r.lit.clear(); r.run(2000)
    ok("drag far down: 1 Hz minimum (2 flashes in 2 s, 250 ms each)", len([t for t, c in r.lit if c]) == 2, r.lit)
    r.y = 200; r.ev(light, PRESSED); r.y = 0; r.ev(light, PRESSING); r.y = -400; r.ev(light, PRESSING); r.click(light)
    ok("drag far up: capped at 10 Hz", "10 Hz  White" in T(), T())
    for _ in range(4): r.ev(light, PRESSED); r.ev(light, LONG); r.click(light)
    r.lit.clear(); r.run(500); cols = [c for t, c in r.lit if c]
    ok("hold x4: Police, flashes alternate red and blue", "Police" in "".join(T()) and set(cols) == {0xf800, 0x001f} and all(a != b for a, b in zip(cols, cols[1:])), cols)
    ok("... the holds did not stop it", len(cols) == 5)
    tap(); r.lit.clear(); r.run(2000)
    ok("tap: stopped, dark, texts back, screen-off given back (0)", not r.lit and r.so_log[-1] == 0 and r.so == 0 and not r.hidden(r.labels(light)[0]), (r.lit, r.so_log))
    tap(); r.tick += 10 * 60 * 1000 + 10; r.timer_cb(); r.lit.clear(); r.run(500)
    ok("10 min without a touch: it stops by itself and gives screen-off back", not r.lit and r.so == 0 and not r.hidden(r.labels(light)[0]), (r.lit[:3], r.so_log))
    tap(); r.run(100); r.so_log.clear()
    st = r.app_state(); code = max(a for a, n in r.sizes.items() if n >= 1800 and a != st); r.freed.clear(); r.bri.clear(); r.gesture(2)
    ok("closing while flashing gives screen-off back (0)", r.so_log == [0] and r.so == 0, r.so_log)
    ok("back: destroy restored the user's brightness, freed state and code, saved 10 Hz Police", r.bri == [130] and r.kv == 130 and st in r.freed and code in r.freed and r.files.get("/user/strobe.sav") == struct.pack("<III", 0x31425453, 10, 4), (r.bri, r.files.get("/user/strobe.sav")))
    e.write(code, b"\xff\xde" * (r.sizes[code] // 2))
    try: r.tick += 5000; e.call(0x2c28a46c); f = None
    except Exception as x: f = x
    ok("no callback into the unloaded code", f is None, f)
    r.click(r.children(r.list)[1]); ok("reopened: 10 Hz Police restored", "10 Hz  Police" in r.alltext(r.root()), r.alltext(r.root()))
    ok("adaptive brightness off (all of the above): the sensor timer untouched", not r.als_log, r.als_log)
    r.gesture(2); r.adaptive = 1; r.als_run = 1; r.bri.clear(); r.click(r.children(r.list)[1])
    ok("adaptive on: opening stops the sensor timer, then full brightness", r.als_log == ["stop"] and r.bri == [255], (r.als_log, r.bri))
    r.als_run = 1; r.run(20)
    ok("... restarted behind our back: stopped again, full brightness again", r.als_log == ["stop", "stop"] and r.bri == [255, 255], (r.als_log, r.bri))
    r.bri.clear(); r.gesture(2)
    ok("... closing: the user's brightness, then the sensor timer started again", r.bri == [130] and r.kv == 130 and r.als_log[-1] == "start" and r.als_run == 1, (r.bri, r.als_log))
    print("%d/%d passed" % (sum(res), len(res))); return 0 if all(res) else 1
sys.exit(main())
