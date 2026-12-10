# SPDX-License-Identifier: Apache-2.0
"""Tests of the library entry points (what the Android app calls): an injected socket factory, run_plan with callbacks, list/remove/pull, the in-process validate_fwd. No hardware. python3 -I src/device/test_f3_lib.py"""
import hashlib, os, random, socket, sys, tempfile, threading
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "firmware")); sys.path.insert(0, os.path.join(HERE, "..", "f3x"))
import f3_link as L, f3_flash as F, f3x_install as I, f3_pull as P, validate_fwd
from mock_watch import Watch
F.pause = lambda s: None; L.time.sleep = lambda s: None; P.time.sleep = lambda s: None
n_ok = 0
def check(cond, what):
    global n_ok
    if not cond: sys.exit("FAIL: " + what)
    n_ok += 1; print("  ok  ", what)
def raises(fn, text=""):
    try: fn()
    except L.Error as e: return text in str(e)
    return False

# 1. open_link with an injected factory: retries, then connects; the address is validated first
class Sock:
    """what the Android adapter looks like to Link: connect(addr, channel) is the only extra"""
    def __init__(self, inner, fail): self.inner = inner; self.fail = fail
    def settimeout(self, t): self.inner.settimeout(t)
    def connect(self, target):
        self.target = target
        if self.fail: raise OSError("busy")
    def __getattr__(self, n): return getattr(self.inner, n)
w = Watch(); made = []
def factory():
    a, b = socket.socketpair(); threading.Thread(target=w.serve, args=(b,), daemon=True).start(); s = Sock(a, len(made) < 2); made.append(s); return s
link = L.open_link("00:11:22:33:44:55", factory=factory, retry_delay=0)
check(len(made) == 3 and made[2].target == ("00:11:22:33:44:55", L.CHANNEL), "a busy answer is retried and the channel number goes to the factory's socket")
link.close()
made.clear(); check(raises(lambda: L.open_link("00:11:22:33:44:55", attempts=2, factory=lambda: Sock(socket.socketpair()[0], True), retry_delay=0), "cannot connect"), "all attempts failing is an Error")
check(raises(lambda: L.open_link("nonsense", factory=factory), "no watch address"), "a bad address is refused before the factory is used")

# 2. run_plan: callbacks for log, progress and confirmation
random.seed(7); PKG = bytes(random.getrandbits(8) for _ in range(100_000))
F.check_package = lambda path: (PKG, hashlib.sha256(PKG).hexdigest())
lines = []; prog = []; asked = []
def confirm(prompt): asked.append(prompt); return "FLASH"
w = Watch(); j = F.Journal(None, lines.append)
reply = F.run_plan("x.bin", w.connect, j, verify=True, do_start=True, confirm=confirm, progress=lambda l, d, t: prog.append((l, d, t)))
check(reply == b"0000" and w.fs[F.OTA_PATH] == PKG and w.log[-1] == "OTA" and len(asked) == 1, "run_plan flashes through the injected connection and asks once")
check(("upload", 100000, 100000) in prog and ("read-back", 100000, 100000) in prog, "progress(label, done, total) is called for the upload and the read-back")
check(any("OTA command sent" in l for l in lines), "the journal's say callback gets the messages")
w = Watch(); check(raises(lambda: F.run_plan("x.bin", w.connect, F.Journal(None, lambda m: None), do_start=True, confirm=lambda p: "no"), "not confirmed") and w.connections == 0, "a wrong confirmation raises before any connection")

# 3. log folder is configurable
d = tempfile.mkdtemp(); os.environ["F3_LOG_DIR"] = d
check(os.path.dirname(F.default_log("f3_flash")) == d, "F3_LOG_DIR sets the log folder"); del os.environ["F3_LOG_DIR"]

# 4. validate_fwd in process
rep = []; bad = False
try: validate_fwd.validate_data(b"x" * 200, "junk.bin", rep.append)
except validate_fwd.Invalid as e: bad = "FWD magic" in str(e)
check(bad and rep and rep[0].startswith("junk.bin 200 bytes"), "validate_fwd raises Invalid and reports through the callback, without exiting")
import importlib; importlib.reload(F); F.pause = lambda s: None
tmp = tempfile.mkdtemp(); fake = os.path.join(tmp, "p.bin"); open(fake, "wb").write(b"\0" * (11 << 20))
check(raises(lambda: F.check_package(fake), "validate_fwd.py refused"), "check_package refuses a junk package of plausible size in process")

# 5. slots and pull as library calls
w = Watch(); j = F.Journal(None, lambda m: None)
check(I.list_slots(w.connect, j, show=False) == [None] * 16, "list_slots on an empty watch")
w.fs["/user/hub/a03.f3x"] = I.TOMBSTONE; I.remove(w.connect, j, 3); check(w.fs["/user/hub/a03.f3x"] == I.TOMBSTONE and w.paths == {"/user/hub/a03.f3x"}, "remove writes the tombstone to that slot only")
check(raises(lambda: I.remove(w.connect, j, 16), "slot must be"), "a slot out of range is refused")
check(raises(lambda: I.install(w.connect, j, b"not an f3x"), "not a valid .f3x"), "install refuses bytes that are not an .f3x before connecting")
w = Watch(); w.fs["/nand/system/image/a.res"] = b"hello" * 100; out = []; got = P.pull(w.connect, ["/nand/system/image/a.res", "/nand/system/image/b.res"], tempfile.mkdtemp(), say=out.append)
check(got == {"/nand/system/image/a.res": 500, "/nand/system/image/b.res": None} and any(l.startswith("MISSING") for l in out), "pull returns what was copied and reports a missing file")
check(raises(lambda: P.pull(w.connect, ["/user/x"], tempfile.mkdtemp()), "refusing"), "pull refuses a path outside the two read-only folders")

# 6. probe_ota: read-only, header only
w = Watch(); l0 = w.connect(); check(L.probe_ota(l0) is None and w.log == ["061"], "probe_ota: no file, answered with nothing but one 061"); l0.close()
w.fs[L.OTA_PATH] = b"x" * 12345; l0 = w.connect(); check(L.probe_ota(l0) == 12345 and w.paths == set(), "probe_ota returns the size and writes nothing"); l0.close()
w.log.clear(); l0 = w.connect(); check(L.read_raw(l0, L.OTA_PATH, limit=40 << 20) == b"x" * 12345 and set(w.log) == {"061", "062"}, "read_raw of the OTA file uses only 061/062"); l0.close()
import f3_stock as S
w = Watch(); out = []; check(S.probe(w.connect, out.append) is None and "no file" in out[0], "f3_stock.probe reports a missing file")
w.fs[L.OTA_PATH] = b"x" * 5000; out = []; check(S.probe(w.connect, out.append) == 5000 and "NOT the size" in out[0], "f3_stock.probe reports the size and that it is not AZA3")
w.log.clear(); o = os.path.join(tempfile.mkdtemp(), "s.bin"); sha, why = S.read(w.connect, o, lambda m: None)
check(open(o, "rb").read() == b"x" * 5000 and sha == hashlib.sha256(b"x" * 5000).hexdigest() and why and set(w.log) <= {"061", "062"}, "f3_stock.read copies the file, keeps an invalid one, writes nothing to the watch")
print("all %d checks passed" % n_ok)
