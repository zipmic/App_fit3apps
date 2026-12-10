# SPDX-License-Identifier: Apache-2.0
"""PC test of f3_android.py with a fake Kotlin socket (a socketpair to the mock watch): proves the adapter speaks the protocol. python3 -I android/tests/test_f3_android.py"""
import os, sys, socket, threading, tempfile, random, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.join(HERE, "..", "..", "src"); PY = os.path.join(HERE, "..", "app", "src", "main", "python")
for d in ("device", "f3x", "firmware"): sys.path.insert(0, os.path.join(SRC, d))
sys.path.insert(0, PY)
import f3_android as A, f3_link as L, f3_flash as F, f3x_install as I
from mock_watch import Watch
F.pause = lambda s: None; L.time.sleep = lambda s: None
class FakeBt:                      # what BtSocket (Kotlin) offers: write / read(max, ms) -> None on timeout, empty on EOF
    def __init__(self, w): self.w = w; self.s = None
    def connect(self, addr, ch):
        assert (addr, ch) == ("00:11:22:33:44:55", 29); a, b = socket.socketpair(); threading.Thread(target=self.w.serve, args=(b,), daemon=True).start(); self.s = a
    def write(self, d): self.s.sendall(d)
    def read(self, n, ms):
        self.s.settimeout(ms / 1000)
        try: return self.s.recv(n)
        except socket.timeout: return None
    def close(self): self.s.close()
class Adapter:
    def __init__(self, w): self.w = w
    def newSocket(self): return FakeBt(self.w)
class Sink:
    def __init__(self): self.lines = []; self.prog = []
    def line(self, m): self.lines.append(m)
    def progress(self, l, d, t): self.prog.append((l, d, t))
n = 0
def check(c, what):
    global n
    if not c: sys.exit("FAIL: " + what)
    n += 1; print("  ok  ", what)
w = Watch(); ad = Adapter(w); sink = Sink(); logs = tempfile.mkdtemp(); addr = "00:11:22:33:44:55"
check(A.list_slots(addr, ad, sink, logs) == [""] * 16, "list_slots through the adapter")
w.fs["/user/hub/a02.f3x"] = I.TOMBSTONE; A.remove(addr, ad, 2, sink, logs); check(w.fs["/user/hub/a02.f3x"] == I.TOMBSTONE and any(f.startswith("f3x_install-") for f in os.listdir(logs)), "remove through the adapter, with a log in the app folder")
random.seed(3); pkg = bytes(random.getrandbits(8) for _ in range(90000)); F.check_package = lambda p: (pkg, hashlib.sha256(pkg).hexdigest())
A.flash(addr, ad, "x.bin", True, False, sink, logs); check(w.fs[F.OTA_PATH] == pkg and ("read-back", 90000, 90000) in sink.prog and "OTA" not in w.log, "upload and verify through the adapter, no OTA command")
w.fs["/nand/system/image/a.res"] = b"x" * 10; check(A.pull(addr, ad, ["/nand/system/image/a.res"], tempfile.mkdtemp(), sink, logs) == {"/nand/system/image/a.res": 10}, "pull through the adapter")
print("all %d checks passed" % n)
