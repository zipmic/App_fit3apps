# SPDX-License-Identifier: Apache-2.0
"""test_fireworks.py: Fireworks in the hub on the real firmware code in the emulator (apps/_lib/apprig.py). Checks a burst at the finger (disc and sparks), its growth and end,
six bursts at once and the reuse of the oldest, the buzz limit, the screen-off flag and the unload."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_lib"))
from apprig import AppRig, Results, need, f3x
F3X = f3x("fireworks")

def main():
    if not need(F3X): return 0
    ok = Results(); r = AppRig(F3X); root = r.open(); surf = r.children(root)[0]; k = r.children(surf)
    hint = k[0]; discs = [k[1 + 7 * i] for i in range(6)]; sparks = [k[2 + 7 * i: 8 + 7 * i] for i in range(6)]
    live = lambda: sum(1 for d in discs if not r.hidden(d))
    ok("opens: 'Touch me!', nothing burning, screen not kept on", r.text(hint) == "Touch me!" and live() == 0 and r.so == 0)
    r.calls.clear(); r.press(surf, (60, 100))
    ok("a touch at (60, 100): a burst there (disc centre, six sparks), hint gone, a buzz, screen kept on", live() == 1 and r.center(discs[0]) == (60, 100) and all(not r.hidden(x) for x in sparks[0])
       and r.hidden(hint) and r.motors(1) == [("motor", 1, 1)] and r.so == 1, (r.center(discs[0]), r.calls))
    c0 = r.bg.get(discs[0]); ok("... disc and sparks in the same bright colour", c0 and all(r.bg.get(x) == c0 for x in sparks[0]), hex(c0 or 0))
    r.run(390, 30); w = r.size(discs[0])[0]; sx, sy = r.center(sparks[0][0])
    ok("half-way: the disc has grown (about 63 px), the top spark flew up about 39 px", 55 <= w <= 70 and sx == 60 and 30 <= 100 - sy <= 45, (w, (sx, sy)))
    r.run(450, 30); ok("after 0.8 s the burst is gone", live() == 0)
    r.calls.clear()
    for i in range(7): r.press(surf, (40 + 25 * i, 300)); r.tick += 10
    ok("seven quick touches: six bursts on screen (the oldest reused), one buzz (at most every 0.3 s)", live() == 6 and len(r.motors()) == 1 and r.center(discs[1]) == (190, 300) and r.center(discs[0]) == (165, 300), (live(), r.calls, r.center(discs[1])))
    r.run(1000, 30); ok("all gone a second later", live() == 0)
    r.run(120000, 1000); ok("2 minutes without a touch: screen-off given back", r.so == 0)
    r.press(surf, (128, 200)); ok("a touch keeps it on again", r.so == 1)
    st, code = r.close(); ok("closing: freed, screen-off as found", st in r.freed and code in r.freed and r.sizes.get(code, 0) >= 1400 and r.so == 0, ([hex(x) for x in r.freed], r.sizes.get(code)))
    ok("no callback into the unloaded code", r.unloaded_ok(code) is None)
    return ok.done()
sys.exit(main())
