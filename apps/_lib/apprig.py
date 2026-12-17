# SPDX-License-Identifier: Apache-2.0
"""apprig.py: the emulator rig shared by the tests in apps/ (an app installed as a .f3x in the hub, on the real firmware code; see apps/colorlight/test_colorlight.py for the set-up).

Recorded: the screen-off flag (so, so_log), the saved brightness (kv, bri), the adaptive-brightness sensor timer (adaptive, als_run, als_log), the finger (pt). Helpers: open the app,
advance the fake tick through the app's timer, send events, read coordinates, close it and check that nothing calls into the unloaded code."""
import os, struct, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src", "emu"))
from rig import Rig as _Rig, A
IMG = os.path.join(ROOT, "local/re/main-hubtest.bin")
PRESSED, PRESSING, LONG, CLICKED, RELEASED, GESTURE = 1, 2, 5, 7, 8, 12


class AppRig(_Rig):
    def __init__(self, f3x):
        super().__init__(IMG); e = self.e
        self.so = 0; self.so_log = []
        e.hook(0x2c224d60, lambda em: (setattr(self, "so", em.arg(0)), self.so_log.append(em.arg(0))) and 0)
        e.hook(0x2c224d6c, lambda em: self.so)
        self.kv = 130; self.bri = []
        e.hook(0x2c0e4570, lambda em: self.kv)
        e.hook(0x2c0e44c4, lambda em: (self.bri.append(em.arg(0)), setattr(self, "kv", em.arg(0))) and 0)
        self.adaptive = 0; self.als_run = 0; self.als_log = []
        e.hook(0x2c0e4150, lambda em: self.adaptive)
        e.hook(0x2c14de74, lambda em: self.als_run)
        e.hook(0x2c14deac, lambda em: (self.als_log.append("stop"), setattr(self, "als_run", 0)) and 0)
        e.hook(0x2c14df80, lambda em: (self.als_log.append("start"), setattr(self, "als_run", 1)) and 0)
        self.bg = {}; self.bg_log = []                                         # set_bg_color: recorded per object (the style itself is not set: nothing reads it back)
        e.hook(0x2c27d53c, lambda em: (self.bg.__setitem__(em.arg(0), em.arg(1) & 0xffff), self.bg_log.append((self.tick, em.arg(0), em.arg(1) & 0xffff))) and 0)
        self.pt = (128, 200)
        e.hook(0x2c279310, lambda em: (self.e.w32(em.arg(1), self.pt[0] & 0xffffffff), self.e.w32(em.arg(1) + 4, self.pt[1] & 0xffffffff)) and 0)
        self.files["/user/hub/a00.f3x"] = open(f3x, "rb").read()
        self.create(); self.list = self.children(self.scr)[1]
    def open(self): self.click(self.children(self.list)[1]); return self.root()
    def root(self): k = self.children(self.scr); return k[2] if len(k) > 2 else None
    def app_state(self): return self.e.u32(self.win + 16)
    def ev(self, o, code): self.e.call(A["event_send"], o, code, 0)
    def press(self, o, pt=None):
        if pt: self.pt = pt
        self.ev(o, PRESSED)
    def tap(self, o, pt=None): self.press(o, pt); self.ev(o, RELEASED); self.click(o)
    def run(self, ms, step=10):
        for _ in range(ms // step): self.tick += step; self.timer_cb()
    def coords(self, o):
        self.e.call(0x2c278d2c, self.root()); return struct.unpack("<4i", bytes(self.e.read(o + 0x14, 16)))
    def size(self, o): x1, y1, x2, y2 = self.coords(o); return (x2 - x1 + 1, y2 - y1 + 1)
    def center(self, o): x1, y1, x2, y2 = self.coords(o); return ((x1 + x2 + 1) // 2, (y1 + y2 + 1) // 2)
    def motors(self, kind=None): return [c for c in self.calls if c[0] == "motor" and (kind is None or c[1] == kind)]
    def close(self):
        """back gestures until the app is gone; returns (state, code block, freed) for the checks"""
        st = self.app_state(); self.freed.clear()
        for _ in range(4):
            if self.app_state() == 0 or self.root() is None: break
            self.gesture(2)
        other = [a for a in self.freed if a != st]                          # the hub frees the app's code block after destroy: the other block freed
        return st, (max(other, key=lambda a: self.sizes.get(a, 0)) if other else 0)
    def unloaded_ok(self, code):
        self.e.write(code, b"\xff\xde" * (self.sizes[code] // 2))
        try: self.tick += 5000; self.e.call(0x2c28a46c); return None
        except Exception as x: return x


class Results:
    def __init__(self): self.res = []
    def __call__(self, name, cond, obs=""):
        self.res.append(bool(cond)); print("%s %s %s" % ("PASS" if cond else "FAIL", name, "" if cond else obs))
    def done(self): print("%d/%d passed" % (sum(self.res), len(self.res))); return 0 if all(self.res) else 1


def need(*paths):
    for p in (IMG,) + paths:
        if not os.path.exists(p): print("SKIP: need", os.path.relpath(p, ROOT)); return False
    return True


def f3x(name): return os.path.join(ROOT, "build/f3x/%s.f3x" % name)
