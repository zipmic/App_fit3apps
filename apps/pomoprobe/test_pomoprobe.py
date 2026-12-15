# SPDX-License-Identifier: Apache-2.0
"""test_pomoprobe.py: Pomo Probe as an installed .f3x in the Application Hub, on the real firmware code in the emulator (src/emu, knowledge/emulator.md).

    python3 -I src/build_firmware.py local/firmware/stock-aza3.bin local/firmware/fit3-hubtest.bin --hub counter --no-native-transitions
    python3 -I src/firmware/fwx.py local/firmware/fit3-hubtest.bin main local/re/main-hubtest.bin
    python3 -I tools/f3x.py build apps/pomoprobe/pomoprobe.c
    python3 -I apps/pomoprobe/test_pomoprobe.py

The five scenarios of knowledge/background.md with two fake clocks (lv_tick_get and rtc_get_seconds, hooked) and the native timer service recorded (timer_svc_add, hooked). "Screen off" is
modelled the way the GUI loop behaves in the disassembly: the clocks advance and the app's LVGL timer is not called. Also checks that no callback into the app's code survives destroy: the
freed code block is overwritten with undefined instructions, then the firmware's own lv_timer_handler runs. What only the watch can answer: whether the real clocks advance in deep sleep,
whether LVGL timers really stop, what closes the app, and whether the native timer rings."""
import os, struct, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src", "emu"))
from rig import Rig as _Rig, A

IMG = os.path.join(ROOT, "local/re/main-hubtest.bin")
F3X = os.path.join(ROOT, "build/f3x/pomoprobe.f3x")
SAV = "/user/pomoprobe.sav"
MAGIC = 0x31425050
FIELDS = ["magic", "running", "start_rtc", "start_tick", "buzzed", "max_gap", "opens", "closes", "buzzes", "native_id", "native_rtc"]


class Rig(_Rig):
    def __init__(self):
        super().__init__(IMG); self.rtc = 1_700_000_000; self.native = []
        self.e.hook(0x2c0cbac8, lambda em: self.rtc)                         # rtc_get_seconds
        self.e.hook(0x2c0ff44c, lambda em: self.native.append(em.arg(0)) or 7)   # timer_svc_add -> id 7
    def create(self):
        scr = super().create(); self.list = self.children(scr)[1]; return scr
    def root(self): k = self.children(self.scr); return k[2] if len(k) > 2 else None
    def app_state(self): return self.e.u32(self.win + 16)
    def advance(self, ms, ticks=True, period=250):
        """let time pass; with ticks the app's 250 ms timer runs (screen on), without it does not (screen off)"""
        if not ticks: self.tick += ms; self.rtc += ms // 1000; return
        for _ in range(ms // period):
            self.tick += period
            if self.tick // 1000 != (self.tick - period) // 1000: self.rtc += 1
            self.timer_cb()
    def saved(self):
        b = self.files.get(SAV); return dict(zip(FIELDS, struct.unpack("<11I", b))) if b and len(b) == 44 else None


def main():
    for p in (IMG, F3X):
        if not os.path.exists(p): print("SKIP: need %s (see the docstring)" % os.path.relpath(p, ROOT)); return 0
    res = []; ok = lambda name, cond, obs="": (res.append(bool(cond)), print("%s %s %s" % ("PASS" if cond else "FAIL", name, "" if cond else obs)))
    r = Rig(); e = r.e; r.files["/user/hub/a00.f3x"] = open(F3X, "rb").read()
    scr = r.create()
    ok("the hub lists the installed app", [r.alltext(x) for x in r.children(r.list)] == [["Counter"], ["Pomo Probe"]], [r.alltext(x) for x in r.children(r.list)])

    def open_app():
        r.click(r.children(r.list)[1]); root = r.root(); kids = r.children(root)
        return root, kids[-2], kids[-1]                                      # Start/Reset, Native
    def texts(): return r.alltext(r.root())
    def has(t): return any(t in x for x in texts())

    root, b_start, b_native = open_app()
    ok("opens: 1:00, Ready, Start, Native", "1:00" in texts() and "Ready" in texts() and "Start" in texts() and "Native" in texts(), texts())

    # 1. app open, display on
    r.calls.clear(); r.click(b_start); start_rtc = r.rtc
    ok("Start: a tap buzz, Reset shown", ("motor", 1, 1) in r.calls and "Reset" in texts(), (r.calls, texts()))
    r.advance(20_000)
    ok("1. after 20 s with the screen on: 0:40, RTC and tick agree", "0:40" in texts() and "RTC left 40 s" in texts() and "Tick left 40 s" in texts(), texts())
    sv = r.saved(); ok("the start was saved as two timestamps (3 s after the tap, not per tick)", sv and sv["running"] == 1 and sv["start_rtc"] == start_rtc and len(r.writes) == 1, (sv, len(r.writes)))
    r.calls.clear(); r.advance(40_000)
    ok("... at 60 s: 0:00, Done, one strong buzz (motor 4, user setting respected)", "0:00" in texts() and "Done" in texts() and r.calls.count(("motor", 4, 1)) == 1, (texts(), r.calls))
    r.calls.clear(); r.advance(5_000); ok("... and only one", not any(c[0] == "motor" for c in r.calls), r.calls)
    ok("Max gap stays at a timer period with the screen on", "Max gap 0.2 s" in texts() or "Max gap 0.3 s" in texts(), texts())

    # 2. app open, display off: the clocks run, the app's timer does not (GUI loop blocked)
    r.click(b_start); r.click(b_start)                                       # Reset, Start
    r.calls.clear(); r.advance(10_000); r.advance(45_000, ticks=False)
    ok("2. while 'off' nothing of the app ran (no buzz)", not any(c[0] == "motor" for c in r.calls))
    r.advance(250)
    ok("... on wake the first timer call computes 0:05 from the timestamps, not 0:50 from a counter", "0:05" in texts(), texts())
    ok("... and records the gap (45 s)", "Max gap 45.2 s" in texts() or "Max gap 45.0 s" in texts(), texts())
    r.advance(5_000); ok("... then it ends and buzzes on time", "Done" in texts() and ("motor", 4, 1) in r.calls, texts())
    # 2b. the end falls inside the 'off' time: it buzzes at the first call after waking, late
    r.click(b_start); r.click(b_start); r.calls.clear(); r.advance(30_000, ticks=False); r.advance(40_000, ticks=False); r.advance(250)
    ok("2b. an end during 'off' buzzes at the first timer call after waking (late, not lost)", ("motor", 4, 1) in r.calls and "Done" in texts(), (r.calls, texts()))

    # 3. back to the watch face: the window is deleted, destroy runs; nothing of the app may run after that
    r.click(b_start); r.click(b_start); r.advance(10_000); st = r.app_state()
    before = list(texts()); r.tick += 1000; r.rtc += 1; e.call(0x2c28a46c)
    ok("control: with the app open, the firmware's lv_timer_handler does call the app's timer (0:50 -> 0:49)", "0:50" in before and "0:49" in texts(), (before, texts()))
    code_blk = max(a for a, n in r.sizes.items() if n >= 2400 and a != st)  # the relocated image (the largest block that is not the state)
    nw = len(r.writes); r.freed.clear(); r.gesture(2)
    ok("3. leaving: destroy ran (state freed, file written once, closes counted)", r.app_state() == 0 and st in r.freed and len(r.writes) == nw + 1 and r.saved()["closes"] >= 1, (r.freed, len(r.writes) - nw))
    ok("... and the hub freed the code block", code_blk in r.freed, [hex(x) for x in r.freed])
    e.write(code_blk, b"\xff\xde" * (r.sizes[code_blk] // 2))                # udf #0xff everywhere: any call into the old code faults
    r.tick += 60_000; r.calls.clear()
    try: e.call(0x2c28a46c); fault = None                                     # the firmware's lv_timer_handler
    except Exception as x: fault = x
    ok("... no callback into the unloaded code: lv_timer_handler runs with the old code poisoned", fault is None, fault)
    ok("... nothing vibrates while the app is closed", not any(c[0] == "motor" for c in r.calls), r.calls)

    # 5. reopen after the end: computed from the saved start, marked as missed
    r.rtc += 60; root, b_start, b_native = open_app()
    ok("5. reopened after the end: 0:00 and 'Missed, ended ... ago'", "0:00" in texts() and has("Missed, ended"), texts())
    ok("... no 'done' buzz for a missed end (the hub's own tap buzz on opening is allowed)", ("motor", 4, 1) not in r.calls, r.calls)
    ok("... opens and closes counted", r.saved()["opens"] >= 2 or has("Opens"), texts())

    # 4. another app: the hub opens it only after this window is gone, so it is the same as 3; checked through the bundled Counter
    r.click(b_start); r.click(b_start); r.gesture(2); r.click(r.children(r.list)[0])
    ok("4. another app opens after Pomo Probe closed (its state is freed, the Counter is the open app)", "Counter" in r.alltext(r.root()) and r.saved()["running"] == 1, r.alltext(r.root()))
    r.gesture(2)

    # the native timer service: one request per start, recorded, saved
    root, b_start, b_native = open_app(); r.calls.clear(); r.click(b_native)
    ok("Native asks the Timer service for 60 s once and shows 'Native set'", r.native == [60] and "Native set" in texts(), (r.native, texts()))
    r.click(b_native); ok("... a second tap does not add another", r.native == [60])
    r.click(b_start); r.click(b_start); r.click(b_native); ok("... a new start allows a new one", r.native == [60, 60])

    # damaged save files are ignored
    r.gesture(2)
    for bad in (b"junk", struct.pack("<11I", 0x12345678, *([0] * 10)), struct.pack("<11I", MAGIC, 5, *([0] * 9))):
        r.files[SAV] = bad; root, b_start, b_native = open_app()
        ok("a damaged save file is ignored (Ready)", "Ready" in texts() and "1:00" in texts(), (bad[:8], texts())); r.gesture(2)
    print("%d/%d passed" % (sum(res), len(res))); return 0 if all(res) else 1


sys.exit(main())
