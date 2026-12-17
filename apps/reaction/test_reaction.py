# SPDX-License-Identifier: Apache-2.0
"""test_reaction.py: Reaction in the hub on the real firmware code in the emulator (apps/_lib/apprig.py). Checks the random red wait (1.5-4.5 s), the measured time, average and
best, a touch on red or too fast on green ("Too soon!"), the lock after a result, the save file and the unload."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_lib"))
from apprig import AppRig, Results, need, f3x
F3X = f3x("reaction"); SAV = "/user/reaction.sav"; RED, GREEN, ORANGE = 0xc800, 0x07e0, 0xfc00

def main():
    if not need(F3X): return 0
    ok = Results(); r = AppRig(F3X); root = r.open(); surf = r.children(root)[0]; top, word, ms, unit, sub = r.labels(surf)
    col = lambda: r.bg.get(surf)
    def to_green():
        t = r.tick
        while col() != GREEN and r.tick - t < 10000: r.run(5, 5)
        return r.tick - t
    ok("opens: 'Touch to start', black", r.text(word) == "Touch to start" and col() == 0, r.text(word))
    waits = []
    for rt in (250, 310, 190):
        r.press(surf); ok("touch: red, 'Wait...'", col() == RED and r.text(word) == "Wait...") if rt == 250 else None
        waits.append(to_green()); r.run(rt, 5); r.calls.clear(); r.press(surf)
        ok("green, touched after %d ms: shows %d ms, a short buzz" % (rt, rt), r.text(ms) == str(rt) and not r.hidden(ms) and r.motors(1), (r.text(ms), r.calls))
        r.run(700, 5)
    ok("the waits were random and between 1.5 and 4.5 s", all(1500 <= w <= 4505 for w in waits) and len(set(waits)) > 1, waits)
    ok("average of the three (250) and best (190)", r.text(sub) == "Avg 250   Best 190", r.text(sub))
    r.press(surf); r.run(500, 5); r.calls.clear(); r.press(surf)
    ok("a touch while red: 'Too soon!', orange, a long buzz", r.text(word) == "Too soon!" and col() == ORANGE and r.motors(4), (r.text(word), r.calls))
    r.press(surf); ok("... a touch right after is ignored (0.6 s lock)", r.text(word) == "Too soon!")
    r.run(700, 5); r.press(surf); to_green(); r.run(50, 5); r.press(surf)
    ok("a touch 50 ms after green is a guess: 'Too soon!', not counted", r.text(word) == "Too soon!" and r.text(sub) == "Avg 250   Best 190", (r.text(word), r.text(sub)))
    r.run(3100, 5); ok("best 190 saved", r.files.get(SAV) == struct.pack("<2I", 0x31414552, 190), r.files.get(SAV))
    st, code = r.close(); ok("closing: freed", st in r.freed and code in r.freed)
    ok("no callback into the unloaded code", r.unloaded_ok(code) is None)
    root = r.open(); ok("reopened: 'Best 190'", "Best 190" in r.alltext(root), r.alltext(root))
    return ok.done()
sys.exit(main())
