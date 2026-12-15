# SPDX-License-Identifier: Apache-2.0
"""test_pomodoro.py: Pomodoro as an installed .f3x in the Application Hub, on the real firmware code in the emulator (src/emu, knowledge/emulator.md).

    python3 -I src/build_firmware.py local/firmware/stock-aza3.bin local/firmware/fit3-hubtest.bin --hub counter --no-native-transitions
    python3 -I src/firmware/fwx.py local/firmware/fit3-hubtest.bin main local/re/main-hubtest.bin
    python3 -I tools/f3x.py build apps/pomodoro/pomodoro.c
    python3 -I apps/pomodoro/test_pomodoro.py

Two fake clocks (lv_tick_get, rtc_get_seconds) and a fake native Timer service (timer_svc_add / timer_svc_delete, hooked: the real ones need the RTOS). "Screen off" = the clocks run and
the app's timer is not called, as the GUI loop does in the disassembly (knowledge/background.md). Checks: the cycle (4 focus -> long break), pause/resume/skip, ends seen open, late
and while closed, the native alarm added and removed at the right moments, settings, reset, saving, and no callback into the unloaded code after destroy."""
import os, struct, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src", "emu"))
from rig import Rig as _Rig, A

IMG = os.path.join(ROOT, "local/re/main-hubtest.bin")
F3X = os.path.join(ROOT, "build/f3x/pomodoro.f3x")
SAV = "/user/pomodoro.sav"
PRESSED, LONG = 1, 5


class Rig(_Rig):
    def __init__(self):
        super().__init__(IMG); self.rtc = 1_700_000_000; self.timers = {}; self.next_id = 1; self.log = []
        self.e.hook(0x2c0cbac8, lambda em: self.rtc)
        self.e.hook(0x2c0ff44c, self._add); self.e.hook(0x2c0ff560, self._del)
    def _add(self, em):
        i = self.next_id; self.next_id += 1; self.timers[i] = (em.arg(0), self.rtc); self.log.append(("add", em.arg(0))); return i
    def _del(self, em):
        i = em.arg(0); self.log.append(("del", i)); return 1 if self.timers.pop(i, None) else 0
    def service(self):
        """the firmware's check, once per second: a timer rings at begin + duration + 1"""
        for i, (d, b) in list(self.timers.items()):
            if self.rtc >= b + d + 1: self.timers.pop(i); self.log.append(("ring", d))
    def create(self):
        scr = super().create(); self.list = self.children(scr)[1]; return scr
    def root(self): k = self.children(self.scr); return k[2] if len(k) > 2 else None
    def app_state(self): return self.e.u32(self.win + 16)
    def advance(self, s, on=True):
        for _ in range(s * 2):
            self.tick += 500
            if self.tick % 1000 == 0: self.rtc += 1; self.service()
            if on and self.root() is not None: self.timer_cb()


def main():
    for p in (IMG, F3X):
        if not os.path.exists(p): print("SKIP: need %s (see the docstring)" % os.path.relpath(p, ROOT)); return 0
    res = []; ok = lambda name, cond, obs="": (res.append(bool(cond)), print("%s %s %s" % ("PASS" if cond else "FAIL", name, "" if cond else obs)))
    r = Rig(); e = r.e; r.files["/user/hub/a00.f3x"] = open(F3X, "rb").read(); scr = r.create()

    class P: pass
    def open_app():
        r.click(r.children(r.list)[1]); p = P(); root = r.root(); k = r.children(root)
        p.root, p.card, p.main, p.skip, p.ov = root, k[1], k[2], k[3], k[4]
        o = r.children(p.ov); p.minus = [o[2], o[5], o[8]]; p.plus = [o[3], o[6], o[9]]; p.alarm, p.reset, p.close = o[11], o[12], o[13]
        p.dots = [x for x in r.children(p.card) if not r.labels(x)]
        return p
    T = lambda: r.alltext(r.root())
    tap = lambda o: (r.e.call(A["event_send"], o, PRESSED, 0), r.click(o))
    def hold(p): r.e.call(A["event_send"], p.card, PRESSED, 0); r.e.call(A["event_send"], p.card, LONG, 0); r.click(p.card)
    buzz = lambda: r.calls.count(("motor", 4, 1))

    p = open_app()
    ok("opens: Focus 25:00, Start, Skip, settings hint", T()[:4] == ["Pomodoro", "Focus", "25:00", "Hold card: settings"] and "Start" in T() and "Skip" in T(), T())

    # a full focus with the app open and the screen on
    r.log.clear(); tap(p.main)
    ok("Start: running, the native alarm asked for 1500 s", "Running, alarm set" in T() and r.log == [("add", 1500)] and "Pause" in T(), (T(), r.log))
    r.advance(600); ok("10 min later: 15:00", "15:00" in T(), T())
    tap(p.main); ok("Pause: Paused at 15:00, the native alarm removed", "Paused" in T() and "15:00" in T() and r.log[-1] == ("del", 1) and not r.timers, (T(), r.log))
    r.advance(300); ok("paused 5 min: still 15:00", "15:00" in T(), T())
    tap(p.main); ok("Resume: the native alarm asked for the 900 s left", r.log[-1] == ("add", 900) and "Running, alarm set" in T(), r.log)
    r.calls.clear(); r.advance(900)
    ok("the end with the app open: one strong buzz, 'Focus done!', Short break 5:00 ready, first dot", buzz() == 1 and "Focus done!" in T() and "Short break" in T() and "5:00" in T(), (T(), r.calls))
    ok("... the app removed the native alarm before the firmware rang it (no double alert)", ("ring", 900) not in r.log and r.log[-1][0] == "del", r.log)
    sv = r.files.get(SAV); ok("... saved (3 s after the change)", sv is not None and len(sv) == 44, sv and len(sv))

    # screen off during a break: LVGL timers do not run; the firmware rings; on wake, no second buzz
    tap(p.main); r.calls.clear(); r.advance(60); r.advance(300, on=False)
    ok("screen off over the end of a break: the firmware's alarm rang", ("ring", 300) in r.log, r.log)
    r.advance(1); ok("... on wake: 'Break ended 1:01 ago', Focus ready, no late second buzz from the app", buzz() == 0 and "Break ended 1:01 ago" in T() and "Focus" in T() and "25:00" in T(), (T(), r.calls))

    # alarm off: a late end on wake does buzz
    hold(p); ok("hold the card: settings (Focus 25, Short 5, Long 15, alarm On)", not r.hidden(p.ov) and all(x in r.alltext(p.ov) for x in ("Focus 25 min", "Short 5 min", "Long 15 min", "On")), r.alltext(p.ov))
    tap(p.alarm); ok("Alarm if closed: Off", "Off" in r.alltext(p.ov))
    tap(p.minus[0]); tap(p.minus[0]); tap(p.minus[0]); tap(p.minus[0]); ok("Focus 25 -> 5 min, and the ready focus shows 5:00", "Focus 5 min" in r.alltext(p.ov) and "5:00" in T(), r.alltext(p.ov))
    r.calls.clear(); r.gesture(2); ok("back closes the settings first", r.hidden(p.ov) and r.app_state() != 0)
    r.log.clear(); tap(p.main); ok("alarm off: Start adds no native alarm", r.log == [] and "Running" in T(), (r.log, T()))
    r.calls.clear(); r.advance(10); r.advance(400, on=False); r.advance(1)
    ok("alarm off, screen off over the end: the app buzzes once on wake (late, not lost)", buzz() == 1 and "Short break" in T(), (T(), r.calls))
    tap(p.skip); ok("Skip a break: Focus ready, no count", "Focus" in T() and "5:00" in T(), T())

    # the 4th focus leads to a long break; dots
    tap(p.main); r.advance(301); tap(p.skip)                                   # focus 3 (1 and 2 were counted above)
    tap(p.main); r.advance(301)
    ok("the 4th focus ends in a Long break 15:00", "Long break" in T() and "15:00" in T(), T())
    tap(p.main); r.advance(901); ok("after the long break: Focus again", "Focus" in T() and "Break over" in T(), T())

    # leave while running; the firmware rings; reopen after the end
    hold(p); tap(p.alarm); tap(p.close)                                        # alarm back on
    r.log.clear(); tap(p.main); st = r.app_state(); code = max(a for a, n in r.sizes.items() if n >= 3500 and a != st)
    nw = len(r.writes); r.freed.clear(); r.gesture(2)
    ok("leaving while running: destroy ran, the file was written, the code block freed, the native alarm kept", st in r.freed and code in r.freed and len(r.writes) == nw + 1 and r.timers, (r.freed, r.timers))
    e.write(code, b"\xff\xde" * (r.sizes[code] // 2)); r.calls.clear()
    try: r.tick += 60_000; e.call(0x2c28a46c); fault = None
    except Exception as x: fault = x
    ok("... no callback into the unloaded code (lv_timer_handler with the code poisoned)", fault is None, fault)
    r.advance(301 + 120, on=False)
    ok("... the firmware's alarm rang with the app closed", ("ring", 300) in r.log, r.log)
    p = open_app()
    ok("reopened 2 min after the end: 'Focus ended 2:00 ago', Short break ready, no buzz from the app", any(x.startswith("Focus ended 2:0") and x.endswith(" ago") for x in T()) and "Short break" in T() and buzz() == 0, (T(), r.calls))

    # pause, leave, come back: still paused; reset
    tap(p.main); r.advance(60); tap(p.main); left = [x for x in T() if ":" in x and x[0].isdigit()]; r.gesture(2); r.advance(600, on=False); p = open_app()
    ok("paused, closed for 10 min, reopened: still paused at the same time", "Paused" in T() and [x for x in T() if ":" in x and x[0].isdigit()] == left, (T(), left))
    hold(p); tap(p.reset); ok("Reset asks first", "Sure?" in r.alltext(p.ov))
    tap(p.reset); ok("Reset: Focus ready, settings closed", "Focus" in T() and "Start" in T() and r.hidden(p.ov), T())
    r.gesture(2)

    # damaged files
    for bad in (b"junk", struct.pack("<I40x", 0x12345678), struct.pack("<IBBBBBBBB32x", 0x314f4d50, 0, 0, 1, 0, 99, 5, 15, 1)):
        r.files[SAV] = bad; p = open_app(); ok("a damaged save file gives the defaults (Focus 25:00)", "25:00" in T(), (bad[:12], T())); r.gesture(2)
    print("%d/%d passed" % (sum(res), len(res))); return 0 if all(res) else 1


sys.exit(main())
