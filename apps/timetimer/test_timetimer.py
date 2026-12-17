# SPDX-License-Identifier: Apache-2.0
"""test_timetimer.py: Visual Timer in the hub on the real firmware code in the emulator (apps/_lib/apprig.py). Checks the setting by dragging, the shrinking disc (area = time left),
the dots, the time at the top, hold / back to stop, the end (green, three buzzes, the screen given back after a minute), the save file and the unload."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_lib"))
from apprig import AppRig, Results, need, f3x, PRESSED, PRESSING, LONG
F3X = f3x("timetimer"); SAV = "/user/timetimer.sav"

def main():
    if not need(F3X): return 0
    ok = Results(); r = AppRig(F3X); root = r.open(); surf, start = r.children(root)
    k = r.children(surf); disc, dots = k[0], k[1:25]; top, num, unit, hint = r.labels(surf)
    on = lambda: sum(1 for d in dots if not r.hidden(d))
    ok("opens: 5 minutes, full red disc 200 px, 24 dots, Start", r.text(num) == "5" and r.text(unit) == "minutes" and r.size(disc) == (200, 200) and on() == 24 and not r.hidden(start), (r.text(num), r.size(disc), on()))
    ok("... the dots sit on a ring around the disc's centre (128, 192)", r.center(dots[0]) == (128, 80) and r.center(dots[6]) == (240, 192) and r.center(disc) == (128, 192), (r.center(dots[0]), r.center(dots[6]), r.center(disc)))
    r.pt = (128, 300); r.ev(surf, PRESSED); r.pt = (128, 300 - 28 * 3); r.ev(surf, PRESSING); r.click(surf)
    ok("drag up 3 steps: 20 minutes", r.text(num) == "20", r.text(num))
    r.pt = (128, 300); r.ev(surf, PRESSED); r.pt = (128, 300 + 28 * 20); r.ev(surf, PRESSING); r.click(surf)
    ok("drag far down: 1 minute (the shortest), 'minute'", r.text(num) == "1" and r.text(unit) == "minute", (r.text(num), r.text(unit)))
    r.pt = (128, 300); r.ev(surf, PRESSED); r.pt = (128, 300 - 28); r.ev(surf, PRESSING); r.click(surf)
    ok("one step up: 2 minutes", r.text(num) == "2")
    r.calls.clear(); r.click(start)
    ok("Start: running, number and Start hidden, '2:00', screen kept on, 'Hold: stop'", r.hidden(num) and r.hidden(start) and r.so == 1 and r.text(hint) == "Hold: stop", (r.text(top), r.so))
    r.run(30000, 100)
    ok("after 30 s of 2 min: '1:30', disc 173 px (sqrt(3/4) * 200), 18 dots", r.text(top) == "1:30" and abs(r.size(disc)[0] - 173) <= 2 and on() == 18, (r.text(top), r.size(disc), on()))
    ok("... the first dots (from the top, clockwise) went out first", r.hidden(dots[0]) and r.hidden(dots[5]) and not r.hidden(dots[6]))
    r.run(60000, 100)
    ok("after 90 s: '0:30', disc 100 px (a quarter of the area), 6 dots", r.text(top) == "0:30" and abs(r.size(disc)[0] - 100) <= 2 and on() == 6, (r.text(top), r.size(disc), on()))
    r.calls.clear(); r.run(30000, 100)
    ok("the end: green full disc, 'Done!', a long buzz", r.bg.get(disc) == 0x2e48 and r.size(disc) == (200, 200) and r.text(unit) == "Done!" and on() == 0 and r.motors(4), (hex(r.bg.get(disc, 0)), r.text(unit), r.calls))
    r.run(3100, 100); ok("... three long buzzes 1.5 s apart, screen still on", len(r.motors(4)) == 3 and r.so == 1, r.calls)
    r.run(57000, 100); ok("... one minute later the screen may sleep again", r.so == 0)
    r.click(surf); ok("tap: back to the setting (2 minutes, red)", r.text(num) == "2" and not r.hidden(start) and r.bg.get(disc) == 0xe8a4)
    r.click(start); r.run(5000, 100); r.ev(surf, PRESSED); r.ev(surf, LONG); r.click(surf)
    ok("hold while running: stopped, back to the setting, screen given back", not r.hidden(start) and r.text(num) == "2" and r.so == 0)
    r.click(start); r.run(1000, 100); r.gesture(2)
    ok("back while running: stopped, the app stays", r.app_state() != 0 and not r.hidden(start) and r.so == 0)
    r.run(3100, 100); ok("save file: 2 minutes (index 1)", r.files.get(SAV) == struct.pack("<2I", 0x31525456, 1), r.files.get(SAV))
    r.click(start); r.run(1000, 100)
    st, code = r.close()
    ok("closing (back stops it, back again leaves): freed, screen-off as found", st in r.freed and code in r.freed and r.so == 0, (r.so_log[-3:],))
    ok("no callback into the unloaded code", r.unloaded_ok(code) is None)
    return ok.done()
sys.exit(main())
