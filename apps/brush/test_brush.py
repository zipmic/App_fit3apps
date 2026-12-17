# SPDX-License-Identifier: Apache-2.0
"""test_brush.py: Toothbrush in the hub on the real firmware code in the emulator (apps/_lib/apprig.py). Checks the four parts in order with their buzzes and bar, pause / resume,
the end with the star count, back to stop, the save file, the screen-off flag and the unload."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_lib"))
from apprig import AppRig, Results, need, f3x
F3X = f3x("brush"); SAV = "/user/brush.sav"; BLUE, GREEN, CARD = 0x2c9f, 0x2e48, 0x2124

def main():
    if not need(F3X): return 0
    ok = Results(); r = AppRig(F3X); root = r.open(); k = r.children(root)
    top, tm, msg = k[0], k[1], k[2]; cards = k[3:7]; go = k[7]; fills = [r.children(c)[1] for c in cards]
    cols = lambda: [r.bg.get(c) for c in cards]
    ok("opens: 2:00, four grey cards, Start, screen not kept on", r.text(tm) == "2:00" and cols() == [CARD] * 4 and r.text(r.pill(go)) == "Start" and r.so == 0, (r.text(tm), cols()))
    r.calls.clear(); r.click(go)
    ok("Start: top left is blue with its bar, Pause, screen kept on", cols() == [BLUE, CARD, CARD, CARD] and not r.hidden(fills[0]) and r.hidden(fills[1]) and r.text(r.pill(go)) == "Pause" and r.so == 1, cols())
    r.run(15000, 100); ok("15 s: 1:45, the bar half full (51 of 102 px)", r.text(tm) == "1:45" and abs(r.size(fills[0])[0] - 51) <= 1, (r.text(tm), r.size(fills[0])))
    r.calls.clear(); r.run(15000, 100)
    ok("30 s: a short buzz, top left green, top right blue", cols() == [GREEN, BLUE, CARD, CARD] and r.motors(1) == [("motor", 1, 1)], (cols(), r.calls))
    r.click(go); r.run(20000, 100)
    ok("Pause: the time stands (1:30 after 20 s paused), Resume, screen given back", r.text(tm) == "1:30" and r.text(r.pill(go)) == "Resume" and r.so == 0, (r.text(tm), r.so))
    r.click(go); r.run(30000, 100)
    ok("Resume, 30 s later: bottom right is next (the order goes round the mouth)", cols() == [GREEN, GREEN, CARD, BLUE] and r.text(tm) == "1:00", (cols(), r.text(tm)))
    r.run(30000, 100); ok("then bottom left", cols() == [GREEN, GREEN, BLUE, GREEN], cols())
    r.calls.clear(); r.run(30000, 100)
    ok("2:00 brushed: all green, 'Well done!' and 1 star, a long buzz, 'Again', screen given back", cols() == [GREEN] * 4 and r.text(msg) == "Well done!\n1 star" and r.hidden(tm) and r.motors(4) and r.text(r.pill(go)) == "Again" and r.so == 0, (cols(), r.text(msg), r.calls))
    r.run(3100, 100); ok("... saved: 1 star", r.files.get(SAV) == struct.pack("<2I", 0x31525242, 1), r.files.get(SAV))
    r.click(go); ok("Again: starts at top left", cols() == [BLUE, CARD, CARD, CARD] and r.text(tm) == "2:00", cols())
    r.run(5000, 100); r.gesture(2)
    ok("back while brushing: stopped (2:00, Start), the app stays, no star", r.app_state() != 0 and r.text(tm) == "2:00" and r.text(r.pill(go)) == "Start" and r.so == 0 and cols() == [CARD] * 4)
    r.click(go); r.run(120000, 100); r.run(3100, 100)
    ok("a second full brushing: 2 stars, saved", r.text(msg) == "Well done!\n2 stars" and r.files.get(SAV) == struct.pack("<2I", 0x31525242, 2), r.text(msg))
    st, code = r.close(); ok("closing: freed, screen-off as found", st in r.freed and code in r.freed and r.so == 0)
    ok("no callback into the unloaded code", r.unloaded_ok(code) is None)
    root = r.open(); ok("reopened: the stars are kept (shown after the next brushing)", r.text(r.children(root)[1]) == "2:00")
    return ok.done()
sys.exit(main())
