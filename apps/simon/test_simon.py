# SPDX-License-Identifier: Apache-2.0
"""test_simon.py: Simon in the hub on the real firmware code in the emulator (apps/_lib/apprig.py). The test watches which pads light up (set_bg_color) to learn each sequence,
then plays it back: right answers make it one longer, a wrong one makes it one shorter (never below 1) and shows it again; the best score, the idle end, back, the unload."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_lib"))
from apprig import AppRig, Results, need, f3x
F3X = f3x("simon"); SAV = "/user/simon.sav"; LIT = [0x07e0, 0xf800, 0xffe0, 0x3a9f]

def main():
    if not need(F3X): return 0
    ok = Results(); r = AppRig(F3X); root = r.open(); k = r.children(root); top, stat = k[0], k[1]; pads = k[2:6]; start = k[6]
    def watch():                                                   # run the show; return the pads lit, in order, and the time it took
        r.bg_log.clear(); t = r.tick
        for _ in range(3000):
            if r.text(stat) == "Your turn": break
            r.run(20, 20)
        return [pads.index(o) for _, o, c in r.bg_log if o in pads and c == LIT[pads.index(o)]], r.tick - t
    ok("opens: 'Best 0', Start, screen not kept on", r.text(top) == "Best 0" and not r.hidden(start) and r.so == 0, r.text(top))
    r.click(start); seq, _ = watch()
    ok("Start: level 1, one pad shown, then 'Your turn'; screen kept on", len(seq) == 1 and r.text(top) == "Level 1   Best 0" and r.so == 1 and r.hidden(start), (seq, r.text(top)))
    times = []
    for n in range(1, 6):
        r.calls.clear()
        for p in seq: r.press(pads[p])
        ok("level %d played right: a buzz per pad, 'Yes!'" % n, r.text(stat) == "Yes!" and len(r.motors(1)) == n, (r.text(stat), r.calls))
        r.run(700, 20); prev = seq; seq, dt = watch(); times.append(dt / len(seq))
        ok("... next sequence is the old one plus one pad (%d)" % (n + 1), seq[:-1] == prev and len(seq) == n + 1, (prev, seq))
    ok("it gets faster: the time per pad goes down", times[-1] < times[0], times)
    ok("level 6, best 5", r.text(top) == "Level 6   Best 5", r.text(top))
    r.calls.clear(); wrong = (seq[0] + 1) % 4; r.press(pads[wrong])
    ok("a wrong pad: long buzz, 'Oops! Again', all pads flash", r.motors(4) and r.text(stat) == "Oops! Again" and all(r.bg.get(p) == LIT[i] for i, p in enumerate(pads)), (r.calls, r.text(stat)))
    r.run(600, 20); seq2, _ = watch()
    ok("... the sequence is shown again one step shorter (5), the same pads", seq2 == seq[:5] and r.text(top) == "Level 5   Best 5", (seq, seq2, r.text(top)))
    for _ in range(6):                                              # wrong again and again: never below 1
        r.press(pads[(seq2[0] + 1) % 4]); r.run(600, 20); seq2, _ = watch()
    ok("many mistakes: it stops at level 1", len(seq2) == 1 and r.text(top) == "Level 1   Best 5", (seq2, r.text(top)))
    r.run(3100, 20); ok("best 5 saved", r.files.get(SAV) == struct.pack("<2I", 0x314d4953, 5), r.files.get(SAV))
    r.run(60000, 100); ok("one minute without a touch on your turn: the game ends (Start, screen given back)", not r.hidden(start) and r.so == 0 and r.text(top) == "Best 5")
    r.click(start); watch(); r.gesture(2)
    ok("back during a game ends it, the app stays", r.app_state() != 0 and not r.hidden(start) and r.so == 0)
    r.click(start); watch()
    st, code = r.close(); ok("closing: freed, screen-off as found", st in r.freed and code in r.freed and r.so == 0)
    ok("no callback into the unloaded code", r.unloaded_ok(code) is None)
    root = r.open(); ok("reopened: 'Best 5'", r.text(r.children(root)[0]) == "Best 5")
    return ok.done()
sys.exit(main())
