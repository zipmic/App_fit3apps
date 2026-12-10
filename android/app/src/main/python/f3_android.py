# SPDX-License-Identifier: Apache-2.0
"""f3_android.py: the thin Python side of the Android app. The Bluetooth socket is Kotlin's (BtSocket); this wraps it in the socket interface that f3_link.Link expects and exposes
one function per operation of the toolkit (the same library calls the command-line tools use). `bt` objects only need: connect(addr, channel), write(bytes), read(max, timeout_ms) -> bytes | None (timeout) | empty (closed), close()."""
import os, socket
import f3_link as L, f3_flash as F, f3x_install as I, f3_pull as P, f3x


class AndroidSocket:
    def __init__(self, bt): self.bt = bt; self.timeout = None
    def settimeout(self, t): self.timeout = t
    def connect(self, target):
        try: self.bt.connect(target[0], target[1])
        except Exception as e: raise OSError(str(e))
    def sendall(self, data):
        try: self.bt.write(bytes(data))
        except Exception as e: raise OSError(str(e))
    send = sendall
    def recv(self, n):
        ms = 30000 if self.timeout is None else max(0, int(self.timeout * 1000))
        try: got = self.bt.read(n, ms)
        except Exception as e: raise OSError(str(e))
        if got is None: raise socket.timeout("timed out")
        return bytes(got)                                     # b"" means the other side closed
    def close(self):
        try: self.bt.close()
        except Exception: pass


def connector(addr, adapter):
    """-> connect(): an open Link. `adapter.newSocket()` gives a fresh unconnected Kotlin socket"""
    return lambda: L.open_link(addr, factory=lambda: AndroidSocket(adapter.newSocket()))


def _journal(prefix, say, log_dir):
    os.environ["F3_LOG_DIR"] = log_dir
    return F.Journal(F.default_log(prefix), say)


def _say(sink): return lambda m: sink.line(str(m))


def check_f3x(data):
    """-> (name, image bytes, relocations); raises f3x.Error when the file is not an app for this firmware"""
    app = f3x.parse(bytes(data)); return app["name"], len(app["image"]), len(app["relocs"])


def list_slots(addr, adapter, sink, log_dir):
    j = _journal("f3x_install", _say(sink), log_dir)
    try: table = I.list_slots(connector(addr, adapter), j)
    finally: j.close()
    return ["" if e is None else "free" if e[0] == "free" else e[1] for e in table]


def install(addr, adapter, data, label, slot, force, sink, log_dir):
    j = _journal("f3x_install", _say(sink), log_dir)
    try: return I.install(connector(addr, adapter), j, bytes(data), label, None if slot < 0 else slot, force)
    finally: j.close()


def remove(addr, adapter, slot, sink, log_dir):
    j = _journal("f3x_install", _say(sink), log_dir)
    try: I.remove(connector(addr, adapter), j, slot)
    finally: j.close()


def check_package(path):
    """local checks of a firmware package (the watch is not touched): -> sha256 hex, raises f3_link.Error"""
    return F.check_package(path)[1]


def flash(addr, adapter, path, verify, start, sink, log_dir):
    """upload (always), verify (optional), start the update (optional). The caller has already asked for both confirmations; the library's own FLASH prompt is skipped"""
    j = _journal("f3_flash", _say(sink), log_dir)
    try: F.run_plan(path, connector(addr, adapter), j, do_upload=True, verify=verify, do_start=start, yes_flash=True, progress=lambda label, d, t: sink.progress(label, d, t))
    finally: j.close()


def pull(addr, adapter, paths, out, sink, log_dir):
    return P.pull(connector(addr, adapter), list(paths), out, say=_say(sink), progress=lambda p, d, t: sink.progress(p, d, t))
