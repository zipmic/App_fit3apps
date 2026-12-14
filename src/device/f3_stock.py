# SPDX-License-Identifier: Apache-2.0
"""f3_stock.py: does YOUR watch still hold the stock update package, and can it be copied to a file? Read-only: it only asks (061/062), nothing is written to the watch.
    python3 -I src/device/f3_stock.py --addr AA:BB:CC:DD:EE:FF                  # asks whether /user/ota/R390_WEB_FOTA.bin exists and how big it is
    python3 -I src/device/f3_stock.py --addr AA:BB:CC:DD:EE:FF --read out.bin   # also copies it (about as long as an upload), then checks it (validate_fwd) and prints its SHA-256
The file is Samsung's: keep it for your own use (see docs/legal.md)."""
import argparse, hashlib, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
for d in (HERE, os.path.join(HERE, "..", "firmware")):
    if os.path.isdir(d): sys.path.insert(0, d)
import f3_link as L, validate_fwd

LIMIT = 40 << 20
AZA3_SIZE = 18265369


def probe(connect, say=print):
    """returns the size of the OTA file on the watch, or None; reads one header and closes the link"""
    link = connect()
    try: size = L.probe_ota(link)
    finally: link.close()
    say("no file %s on the watch" % L.OTA_PATH if size is None else "%s exists: %d bytes%s" % (L.OTA_PATH, size, " (the size of R390XXU0AZA3)" if size == AZA3_SIZE else " (NOT the size of R390XXU0AZA3 = %d)" % AZA3_SIZE))
    return size


def read(connect, out, say=print, progress=None):
    """copies the OTA file to `out`; returns (sha256, validation message or None). The file is kept even when it does not validate, so it can be looked at"""
    link = connect()
    try: data = L.read_raw(link, L.OTA_PATH, LIMIT, progress)
    finally: link.close()
    if data is None: raise L.Error("no file %s on the watch" % L.OTA_PATH)
    open(out, "wb").write(data); sha = hashlib.sha256(data).hexdigest(); say("copied %d bytes to %s, sha256 %s" % (len(data), out, sha))
    try: validate_fwd.validate_data(data, out, lambda m: None); why = None; say("validate_fwd: the structure, every CRC and the stock updater are right (version R390XXU0AZA3)")
    except validate_fwd.Invalid as e: why = str(e); say("validate_fwd refused it: %s" % why)
    return sha, why


def main(argv=None, connect=None, say=print):
    ap = argparse.ArgumentParser(); ap.add_argument("--addr", default=L.ADDR); ap.add_argument("--read", metavar="OUT", help="also copy the file to OUT"); a = ap.parse_args(argv)
    connect = connect or (lambda: L.open_link(a.addr))
    try:
        size = probe(connect, say)
        if a.read and size is not None:
            import time; time.sleep(3); read(connect, a.read, say, lambda n, t: say("  %d/%d B" % (n, t)) if n == t or n % (1 << 20) < 20000 else None)
    except L.Error as e: sys.exit(str(e))
    return 0


if __name__ == "__main__": sys.exit(main())
