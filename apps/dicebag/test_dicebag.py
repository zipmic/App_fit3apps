# SPDX-License-Identifier: Apache-2.0
"""test_dicebag.py: Dice Bag in the hub on the real firmware code in the emulator (apps/_lib/apprig.py). Checks every die's range over many throws (all faces seen), the sum,
the d20 messages, the coin, Starter, Teams (a split of 1..N), the pills, the flicker and buzzes, the save file and the unload."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_lib"))
from apprig import AppRig, Results, need, f3x
F3X = f3x("dicebag"); SAV = "/user/dicebag.sav"

def main():
    if not need(F3X): return 0
    ok = Results(); r = AppRig(F3X); root = r.open(); k = r.children(root)
    top, area, sumL, bmode, bcnt = k; cards = r.children(area); labs = [r.labels(c)[0] for c in cards]
    vis = lambda: [i for i, c in enumerate(cards) if not r.hidden(c)]
    mode = lambda: r.text(r.pill(bmode)); cnt = lambda: r.text(r.pill(bcnt))
    def throw():
        r.calls.clear(); r.click(area); r.run(700, 100); return [r.text(labs[i]) for i in vis()]
    ok("opens: one d20, '-', pills 'd20' / '1 die'", mode() == "d20" and cnt() == "1 die" and vis() == [0] and r.text(labs[0]) == "-", (mode(), cnt(), vis()))
    v = throw(); ok("throw: a number 1..20, a short buzz then a long one", v[0].isdigit() and 1 <= int(v[0]) <= 20 and r.motors(1) and r.motors(4), (v, r.calls))
    seen = set(); msgs = set()
    for _ in range(400):
        v = int(throw()[0]); seen.add(v)
        if v in (1, 20): msgs.add((v, r.text(sumL)))
        elif r.text(sumL): msgs.add(("other", r.text(sumL)))
    ok("400 throws of a d20: every face 1..20 seen, nothing outside", seen == set(range(1, 21)), sorted(seen))
    ok("... 20 says 'Critical!', 1 'Fumble!', nothing else for other numbers", msgs == {(20, "Critical!"), (1, "Fumble!")}, msgs)
    for want_mode, sides in (("d100", 100), ("Starter", None), ("Teams", None), ("Coin", 2), ("d4", 4), ("d6", 6), ("d8", 8), ("d10", 10), ("d12", 12)):
        r.click(bmode)
        if want_mode != mode(): ok("mode order reaches %s" % want_mode, False, mode()); continue
        if sides and sides != 2:
            seen = set()
            for _ in range(sides * 25): seen |= {int(x) for x in throw()}
            ok("%s (%s): every face 1..%d seen, nothing outside" % (want_mode, cnt(), sides), seen == set(range(1, sides + 1)), sorted(seen))
        elif want_mode == "Coin":
            seen = set(); [seen.update(throw()) for _ in range(40)]
            ok("Coin: Heads and Tails, nothing else", seen == {"Heads", "Tails"}, seen)
        elif want_mode == "Starter":
            seen = set()
            for _ in range(100): throw(); seen.add(r.text(sumL))
            ok("Starter, 4 players: 'Player 1..4 starts'", seen == {"Player %d starts" % i for i in range(1, 5)} and cnt() == "4 players", (seen, cnt()))
        elif want_mode == "Teams":
            throw(); a, b = r.text(labs[0]), r.text(labs[1])
            na = [int(x) for x in a.split("\n")[1].split()]; nb = [int(x) for x in b.split("\n")[1].split()]
            ok("Teams, 6 players: two teams of 3, together 1..6, each in order", a.startswith("Team A\n") and len(na) == 3 and len(nb) == 3 and sorted(na + nb) == list(range(1, 7)) and na == sorted(na) and nb == sorted(nb), (a, b))
            for _ in range(6): r.click(bcnt)
            ok("count pill on Teams: 6 -> 12 players", cnt() == "12 players", cnt())
            throw(); a, b = r.text(labs[0]), r.text(labs[1]); na = a.split("\n")[1].split(); nb = b.split("\n")[1].split()
            ok("Teams, 12 players: 6 and 6, all of 1..12", len(na) == 6 and len(nb) == 6 and sorted(int(x) for x in na + nb) == list(range(1, 13)), (a, b))
            r.click(bcnt); ok("... and it wraps to 4 players", cnt() == "4 players", cnt())
    while mode() != "d6": r.click(bmode)
    ok("d6: two dice by default", cnt() == "2 dice" and vis() == [0, 1], (cnt(), vis()))
    sums = set()
    for _ in range(150):
        v = [int(x) for x in throw()]; s = r.text(sumL)
        if s != "Sum %d" % sum(v): ok("the sum matches", False, (v, s)); break
        sums.add(sum(v))
    ok("two d6: 'Sum' is right every time, sums 2..12 seen", sums == set(range(2, 13)), sorted(sums))
    r.click(bcnt); r.click(bcnt); ok("count 2 -> 4 dice: four cards", cnt() == "4 dice" and vis() == [0, 1, 2, 3], (cnt(), vis()))
    r.click(bcnt); ok("... wraps to 1 die", cnt() == "1 die" and vis() == [0])
    r.click(bcnt); r.run(3100, 100)
    f = r.files.get(SAV); ok("saved 3 s after a change: mode d6, counts", f and struct.unpack_from("<2I", f) == (0x31474244, 2) and f[8 + 2] == 2 and f[8 + 9] == 4, f)
    st, code = r.close(); ok("closing: freed", st in r.freed and code in r.freed)
    ok("no callback into the unloaded code", r.unloaded_ok(code) is None)
    root = r.open(); k = r.children(root); ok("reopened: d6, 2 dice", r.text(r.pill(k[3])) == "d6" and r.text(r.pill(k[4])) == "2 dice")
    return ok.done()
sys.exit(main())
