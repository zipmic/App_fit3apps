# SPDX-License-Identifier: Apache-2.0
"""f3_pull.py: copy read-only assets (fonts, images) from the watch to this PC for inspection. Nothing is written to the watch.
    python3 f3_pull.py <out_dir> /nand/system/image/app_worldclock.res [more paths] [--limit BYTES]
Only paths under /nand/system/font/ and /nand/system/image/ are accepted. The files are Samsung's: keep them local, do not redistribute."""
import argparse, os, sys, time
try: import f3_link as F
except ImportError: sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import f3_link as F    # python3 -I does not add the script's folder

ALLOWED = ("/nand/system/font/", "/nand/system/image/")


def check_paths(paths):
    for p in paths:
        if not p.startswith(ALLOWED) or ".." in p or p.endswith("/"): raise F.Error("refusing %r (only %s)" % (p, ", ".join(ALLOWED)))


def pull(connect, paths, out, limit=2 << 20, say=print, progress=None, pause=3):
    """copies each path to the folder `out`, one session per file; returns {path: bytes written or None}. A file that cannot be read is reported and skipped"""
    check_paths(paths); os.makedirs(out, exist_ok=True); done = {}
    for p in paths:
        t0 = time.time(); last = [0]
        def prog(n, total):
            if n == total or time.time() - last[0] > 3: last[0] = time.time(); say("  %s %d/%d B (%.0f%%)" % (os.path.basename(p), n, total, 100 * n / total))
            if progress: progress(p, n, total)
        try:
            link = connect()
            try: data = F.read_raw(link, p, limit, prog)
            finally: link.close()
        except F.Error as e: say("SKIP %s: %s" % (p, e)); done[p] = None; continue
        if data is None: say("MISSING " + p); done[p] = None; continue
        open(os.path.join(out, os.path.basename(p)), "wb").write(data); say("OK %s %d bytes in %.1f s" % (p, len(data), time.time() - t0)); done[p] = len(data); time.sleep(pause)
    return done


def main(argv=None, connect=None, say=print):
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("paths", nargs="+"); ap.add_argument("--limit", type=int, default=2 << 20); ap.add_argument("--addr", default=F.ADDR); a = ap.parse_args(argv)
    try: check_paths(a.paths)
    except F.Error as e: sys.exit(str(e))
    pull(connect or (lambda: F.open_link(a.addr)), a.paths, a.out, a.limit, say); return 0


if __name__ == "__main__": sys.exit(main())
