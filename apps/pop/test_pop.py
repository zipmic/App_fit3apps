# SPDX-License-Identifier: Apache-2.0
"""test_pop.py: Pop! as an installed .f3x in the hub, on the real firmware code in the emulator. Same set-up as apps/strobe/test_strobe.py (main-hubtest.bin, build/f3x/pop.f3x).
Fake tick; the screen-off flag is recorded. Checks the menu, the first shape, hits and misses and how they move the difficulty, that every shape stays inside the play area, the
end of the round, back during a round, the best score file, the screen-off flag and that nothing calls into the code after destroy."""
import os, struct, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src", "emu"))
from rig import Rig as _Rig, A
IMG = os.path.join(ROOT, "local/re/main-hubtest.bin"); F3X = os.path.join(ROOT, "build/f3x/pop.f3x")
PRESSED = 1

class Rig(_Rig):
    def __init__(self):
        super().__init__(IMG); self.so = 0; self.so_log = []
        self.e.hook(0x2c224d60, lambda em: (setattr(self, "so", em.arg(0)), self.so_log.append(em.arg(0))) and 0)
        self.e.hook(0x2c224d6c, lambda em: self.so)
    def create(self):
        scr = super().create(); self.list = self.children(scr)[1]; return scr
    def root(self): k = self.children(self.scr); return k[2] if len(k) > 2 else None
    def app_state(self): return self.e.u32(self.win + 16)
    def ev(self, o, c): self.e.call(A["event_send"], o, c, 0)
    def run(self, ms):
        for _ in range(ms // 20): self.tick += 20; self.timer_cb()
    def coords(self, o):
        self.e.call(0x2c278d2c, self.root()); return struct.unpack("<4i", bytes(self.e.read(o + 0x14, 16)))

def main():
    for p in (IMG, F3X):
        if not os.path.exists(p): print("SKIP: need", os.path.relpath(p, ROOT)); return 0
    res = []; ok = lambda n, c, o="": (res.append(bool(c)), print("%s %s %s" % ("PASS" if c else "FAIL", n, "" if c else o)))
    r = Rig(); e = r.e; r.files["/user/hub/a00.f3x"] = open(F3X, "rb").read(); scr = r.create()
    r.click(r.children(r.list)[1]); root = r.root(); k = r.children(root)
    l_top, l_score, bar, field, l_big, l_mid, l_best, play = k
    hit = r.children(field)[0]; shape = r.children(hit)[0]
    T = lambda: [x for x in r.alltext(root)]
    vis = lambda o: not r.hidden(o)
    ok("menu: 'Pop!', 'Touch the shapes!' (two lines), 'Best 0', Play; no shape, score or bar; screen-off untouched", r.text(l_top) == "Pop!" and r.text(l_mid) == "Touch the\nshapes!" and r.text(l_best) == "Best 0"
       and r.text(r.pill(play)) == "Play" and not vis(hit) and not vis(l_score) and not vis(bar) and not vis(l_big) and r.so_log == [], T())
    r.run(3000); ok("menu: nothing happens by itself", not vis(hit))
    r.calls.clear(); r.click(play)
    ok("Play: round starts, 1:00, score 0, bar, screen-off switched off (1), menu texts hidden", r.text(l_top) == "1:00" and r.text(l_score) == "0" and vis(bar) and r.so_log == [1]
       and not vis(play) and not vis(l_mid) and ("motor", 1, 1) in r.calls, (T(), r.so_log))
    r.ev(hit, PRESSED); ok("no shape for the first 0.6 s; a press there counts nothing", not vis(hit) and r.text(l_score) == "0")
    r.run(600); ok("after 0.6 s a shape appears", vis(hit))
    x1, y1, x2, y2 = r.coords(hit); sx1, sy1, sx2, sy2 = r.coords(shape)
    ok("level 0: the shape is 120 px (a pill 180 x 80 or 80 x 180), the touch area 16 px more on each side", (sx2 - sx1 + 1, sy2 - sy1 + 1) in ((120, 120), (180, 80), (80, 180))
       and sx1 - x1 == 16 and x2 - sx2 == 16 and sy1 - y1 == 16 and y2 - sy2 == 16, (x1, y1, x2, y2, sx1, sy1, sx2, sy2))
    r.calls.clear(); r.ev(hit, PRESSED)
    ok("touch it: score 1, a short buzz", r.text(l_score) == "1" and r.calls.count(("motor", 1, 1)) == 1, (T(), r.calls))
    r.ev(hit, PRESSED); ok("... a second press on the popping shape counts nothing", r.text(l_score) == "1")
    r.run(140); ok("... it stays (white) for 150 ms", vis(hit)); r.run(20); ok("... then goes", not vis(hit))
    r.run(260); ok("... and the next one comes 250 ms later", vis(hit))
    inside = True
    for i in range(14):                                            # 14 more hits: level 15 is capped at 14
        x1, y1, x2, y2 = r.coords(hit); inside &= x1 >= 0 and x2 <= 255 and y1 >= 80 and y2 <= 401
        r.ev(hit, PRESSED); r.run(160); r.run(260)
    w = lambda c: max(c[2] - c[0], c[3] - c[1]) + 1
    sx1, sy1, sx2, sy2 = r.coords(shape)
    ok("15 hits: score 15, shapes got smaller (now 50 px, a pill's long side 75)", r.text(l_score) == "15" and max(sx2 - sx1, sy2 - sy1) + 1 in (50, 75), (T(), r.coords(shape)))
    ok("... every touch area stayed inside the play area (x 0..255, y 80..401)", inside)
    r.run(720); ok("hardest level: a shape goes away after 0.7 s (704 ms) if not touched", not vis(hit))
    r.run(400); ok("... next one 0.4 s later", vis(hit))
    small = w(r.coords(shape)); r.run(3000)
    while not vis(hit): r.run(20)
    ok("after misses it gets easier again: the shape is bigger than before", w(r.coords(shape)) > small, (small, r.coords(shape)))
    left = r.text(l_top); ok("the clock counts down", left.startswith("0:") and left != "0:00", left)
    r.calls.clear(); r.run(60000)
    ok("after 60 s: round over, score shown big, 'hits', 'New best! 15', one long buzz", r.text(l_big) == "15" and vis(l_big) and r.text(l_mid) == "hits"
       and r.text(l_best) == "New best! 15" and r.calls.count(("motor", 4, 1)) == 1 and not vis(hit) and r.text(l_top) == "Pop!", (T(), r.calls))
    ok("... screen-off given back (0)", r.so == 0 and r.so_log == [1, 0], r.so_log)
    ok("... the best score is saved 3 s later", r.files.get("/user/pop.sav") == struct.pack("<II", 0x31504f50, 15), r.files.get("/user/pop.sav"))
    r.click(play); ok("Play again (after the 1.5 s pause): a new round, score 0", r.text(l_score) == "0" and r.text(l_top) == "1:00" and r.so_log[-1] == 1, (T(), r.so_log))
    r.calls.clear(); r.gesture(2)
    ok("back during a round ends the round, the app stays open", r.app_state() != 0 and vis(l_big) and r.text(l_big) == "0" and r.text(l_best) == "Best 15"
       and r.so == 0 and not any(c[0] == "wm_open" for c in r.calls), (T(), r.calls))
    ok("... 'Play again' is hidden for 1.5 s, so late taps do not start a round", not vis(play))
    r.click(play); ok("... a click on it then does nothing", vis(l_big))
    r.run(1500); ok("... then it shows: 'Play again'", vis(play) and r.text(r.pill(play)) == "Play again")
    r.click(play); r.run(600); r.ev(hit, PRESSED); r.ev(hit, PRESSED); r.run(500)
    st = r.app_state(); code = max(a for a, n in r.sizes.items() if n >= 1800 and a != st); r.freed.clear(); r.so_log.clear(); r.gesture(2)
    ok("back in a round first ends it", r.app_state() != 0 and r.so_log == [0]); r.gesture(2)
    ok("back again leaves: state and code freed, screen-off as found, best still 15", st in r.freed and code in r.freed and r.so == 0
       and r.files.get("/user/pop.sav") == struct.pack("<II", 0x31504f50, 15), (r.freed, r.files.get("/user/pop.sav")))
    e.write(code, b"\xff\xde" * (r.sizes[code] // 2))
    try: r.tick += 5000; e.call(0x2c28a46c); f = None
    except Exception as x: f = x
    ok("no callback into the unloaded code", f is None, f)
    r.click(r.children(r.list)[1]); ok("reopened: menu with 'Best 15'", "Best 15" in r.alltext(r.root()) and "Touch the\nshapes!" in r.alltext(r.root()), r.alltext(r.root()))
    print("%d/%d passed" % (sum(res), len(res))); return 0 if all(res) else 1
sys.exit(main())
