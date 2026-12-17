# SPDX-License-Identifier: Apache-2.0
"""test_nightlight.py: Night Light in the hub on the real firmware code in the emulator (apps/_lib/apprig.py). Checks the dim start, colour / brightness / timer gestures, the fade
over the second half of the timer, the end (black, brightness and screen-off given back), a tap after the end, adaptive brightness, the save file and the unload."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_lib"))
from apprig import AppRig, Results, need, f3x, PRESSED, PRESSING, LONG
F3X = f3x("nightlight"); SAV = "/user/nightlight.sav"

def main():
    if not need(F3X): return 0
    ok = Results(); r = AppRig(F3X); root = r.open(); light = r.children(root)[0]; info, hint = r.labels(light)
    col = lambda: r.bg.get(light)
    ok("opens: Amber, brightness 2 of 10 (55) held as the setting, screen kept on, 'Off in 20 min'", col() == 0xfd00 and r.bri == [55] and r.so == 1 and r.text(info) == "Off in 20 min" and not r.hidden(info), (hex(col() or 0), r.bri, r.so, r.text(info)))
    r.run(3100, 100); ok("... the text goes after 3 s; the light stays", r.hidden(info) and col() == 0xfd00)
    r.tap(light); ok("tap: Red, name shown, hint gone", col() == 0xf800 and r.text(info) == "Red" and r.hidden(hint), (hex(col()), r.text(info)))
    r.pt = (128, 200); r.ev(light, PRESSED); r.pt = (128, 140); r.ev(light, PRESSING); r.click(light)
    ok("drag up 60 px: two steps brighter (brightness 4 = 105), no colour change", r.kv == 105 and r.text(info) == "Brightness 4" and col() == 0xf800, (r.kv, r.text(info)))
    for _ in range(3): r.ev(light, PRESSED); r.ev(light, LONG); r.click(light)
    ok("hold x3: timer 20 -> 30 -> 60 -> 5 min, colour unchanged", r.text(info) == "Off in 5 min" and col() == 0xf800, r.text(info))
    r.run(149 * 1000, 1000); ok("first half (2.5 min): full colour", col() == 0xf800, hex(col()))
    r.run(75 * 1000, 1000); c = col()
    ok("half-way through the fade: red at about half (16 of 31)", 14 <= (c >> 11) <= 17 and c & 0x7ff == 0, hex(c))
    ok("... the screen is still kept on, brightness still ours", r.so == 1 and r.kv == 105)
    r.run(76 * 1000, 1000)
    ok("after 5 min: black, the user's brightness (130) and screen-off given back", col() == 0 and r.kv == 130 and r.so == 0, (hex(col()), r.kv, r.so_log))
    r.tap(light); ok("a tap after the end: Red again (same colour), held and kept on again", col() == 0xf800 and r.kv == 105 and r.so == 1, (hex(col()), r.kv))
    r.run(3100, 100)
    ok("save file: Red, brightness 4, timer 5 min", r.files.get(SAV) == struct.pack("<4I", 0x314c474e, 1, 4, 0), r.files.get(SAV))
    st, code = r.close()
    ok("closing: state and code freed, brightness and screen-off as found", st in r.freed and code in r.freed and r.kv == 130 and r.so == 0, (r.kv, r.so))
    ok("no callback into the unloaded code", r.unloaded_ok(code) is None)
    r.adaptive = 1; r.als_run = 1; r.als_log.clear(); root = r.open(); light = r.children(root)[0]
    ok("reopened with adaptive brightness on: Red, brightness 4, sensor stopped", col() == 0xf800 and r.kv == 105 and r.als_log == ["stop"], (hex(col()), r.kv, r.als_log))
    r.run(5 * 60 * 1000 + 1000, 1000)
    ok("... at the end the sensor is started again with the user's brightness", r.als_log == ["stop", "start"] and r.kv == 130, r.als_log)
    r.close(); ok("... closing after the end changes nothing more", r.als_log == ["stop", "start"] and r.kv == 130 and r.so == 0, r.als_log)
    return ok.done()
sys.exit(main())
