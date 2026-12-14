# SPDX-License-Identifier: Apache-2.0
"""f3x.py: the build pipeline for standalone .f3x apps (Galaxy Fit3, firmware R390XXU0AZA3).

    python tools/f3x.py doctor                         # check the toolchain, Python packages and the knowledge base
    python tools/f3x.py new myapp ["My App"]           # scaffold apps/myapp/myapp.c from tools/templates/app.c.tmpl
    python tools/f3x.py build apps/myapp/myapp.c       # audit + compile + validate -> build/f3x/myapp.f3x
    python tools/f3x.py build --all                    # every apps/*/*.c and src/watch/apps/*.c
    python tools/f3x.py audit apps/myapp/myapp.c       # only the firmware-address audit
    python tools/f3x.py check build/f3x/myapp.f3x      # validate an existing file

Build = (1) audit: every firmware address the app can reach (after the preprocessor) must be a known row of knowledge/functions.csv; `never`
rows and unknown addresses fail, rows that are not hardware-proven are listed as warnings; (2) the toolkit's own builder src/f3x/build_f3x.py (it refuses
libc/libgcc, .data/.bss, bad relocations, images over 32 KB); (3) f3x.parse of the result (header, firmware id, CRC, icon, relocations).

Options for build: --name "Shown name" (default: from APP_EXPORT), --icon icon.png (64 x 64 with alpha; default: icon.png or <stem>.png next to the
source, else the drawn kind named like the file, else the hub icon), --out path, --allow 0xADDR (accept one unknown address after you have checked it).

It never talks to a watch. Installing is a separate, deliberate step: python -I src/device/f3x_install.py install build/f3x/<app>.f3x
Needs arm-none-eabi-gcc (PATH, ARM_GNU_BIN, or the default Windows install folder) and numpy + Pillow (the script re-runs itself with local/venv if needed)."""
import argparse, csv, glob, os, re, shutil, subprocess, sys, tempfile, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src", "f3x"))
FW_RANGES = [(0x0c080000, 0x0c400000), (0x2c080000, 0x2c400000), (0x20000000, 0x20200000), (0x3c000000, 0x3d000000)]   # main image (+alias), RAM, the 0x3c.. region
IS_WIN = os.name == "nt"


def rel(path):
    """a path relative to the repository when possible (another drive on Windows: absolute)"""
    try: return os.path.relpath(path, ROOT)
    except ValueError: return os.path.abspath(path)


def venv_python():
    for p in (os.path.join(ROOT, "local", "venv", "Scripts", "python.exe"), os.path.join(ROOT, "local", "venv", "bin", "python")):
        if os.path.exists(p): return p
    return None


def ensure_python():
    try:
        import numpy, PIL  # noqa: F401
        return
    except ImportError:
        vp = venv_python()
        if vp and os.path.abspath(vp) != os.path.abspath(sys.executable):
            sys.exit(subprocess.call([vp, "-I", os.path.abspath(__file__)] + sys.argv[1:]))
        sys.exit("error: numpy and Pillow are needed: python -m venv local/venv, then local/venv/Scripts/pip install numpy pillow (see knowledge/f3x-pipeline.md)")


def find_toolchain():
    cands = [os.environ.get("ARM_GNU_BIN", "")]
    w = shutil.which("arm-none-eabi-gcc")
    if w: cands.insert(0, os.path.dirname(w))
    for base in (r"C:\Program Files (x86)\Arm GNU Toolchain arm-none-eabi", r"C:\Program Files\Arm GNU Toolchain arm-none-eabi", "/opt/arm-gnu-toolchain*", "/usr/local/arm-gnu-toolchain*"):
        cands += sorted(glob.glob(os.path.join(base, "*", "bin")), reverse=True) + sorted(glob.glob(os.path.join(base, "bin")), reverse=True)
    for d in cands:
        if d and os.path.exists(os.path.join(d, "arm-none-eabi-gcc" + (".exe" if IS_WIN else ""))):
            if d not in os.environ["PATH"].split(os.pathsep): os.environ["PATH"] = d + os.pathsep + os.environ["PATH"]
            return d
    return None


def load_kb():
    path = os.path.join(ROOT, "knowledge", "functions.csv")
    if not os.path.exists(path): sys.exit("error: knowledge/functions.csv is missing: run python -I tools/kb_build.py")
    kb = {}
    for r in csv.DictReader(open(path, encoding="utf-8")): kb.setdefault(int(r["address"], 16), []).append(r)
    return kb


def gen_include(wd):
    import gen
    return gen.generate(list(gen.APPS), False, os.path.join(wd, "gen"))


def audit(source, allow=(), quiet=False):
    """addresses in the preprocessed source that fall in firmware ranges, checked against the knowledge base. Returns (errors, warnings)."""
    kb = load_kb(); wd = tempfile.mkdtemp(prefix="f3x_audit_")
    pp = subprocess.run(["arm-none-eabi-gcc", "-E", "-P", "-DF3X_BUILD", "-I" + os.path.join(ROOT, "src", "watch"), "-I" + gen_include(wd), source], capture_output=True, text=True)
    if pp.returncode: return ["preprocessor failed:\n" + pp.stderr], []
    text = re.sub(r"\"(\\.|[^\"\\])*\"", "\"\"", pp.stdout)                    # ignore numbers inside string literals
    found = {}
    for m in re.finditer(r"\b0x([0-9a-fA-F]{8})u?\b", text):
        v = int(m.group(1), 16)
        if any(lo <= v < hi for lo, hi in FW_RANGES): found.setdefault(v & ~1, v)
    errors, warns, rows = [], [], []
    for a in sorted(found):
        alias = a + 0x20000000 if 0x0c080000 <= a < 0x0c400000 else a
        hit = kb.get(alias) or kb.get(alias | 1)
        if a in allow or alias in allow: rows.append((a, "(allowed by --allow)", "-", "-")); warns.append("%#010x accepted by --allow: record it in knowledge/sources/extra_symbols.csv" % a); continue
        if not hit: errors.append("%#010x is not a known firmware address (knowledge/functions.csv). Never guess addresses." % a); rows.append((a, "UNKNOWN", "-", "-")); continue
        r = hit[0]; rows.append((a, r["name"], r["tier"], r["safety"]))
        if r["safety"] == "never": errors.append("%#010x %s is class 'never' (destructive, blocking or safety-critical): %s" % (a, r["name"], r["evidence"][:140]))
        elif r["safety"] == "hub-only": warns.append("%#010x %s belongs to the hub / window manager: an app should not call it" % (a, r["name"]))
        elif r["tier"] not in ("HW",): warns.append("%#010x %s is tier %s / %s: not proven on a watch by the toolkit; test in the emulator, then on the watch" % (a, r["name"], r["tier"], r["safety"]))
    if not quiet:
        print("audit %s: %d firmware addresses reachable after preprocessing (ui.h helpers included; unused ones are dropped at link time)" % (rel(source), len(rows)))
        for a, n, t, s in rows: print("  %#010x  %-32s %-10s %s" % (a, n, t, s))
    return errors, warns


def default_icon(source):
    d = os.path.dirname(os.path.abspath(source)); stem = os.path.splitext(os.path.basename(source))[0]
    for p in (os.path.join(d, "icon.png"), os.path.join(d, stem + ".png")):
        if os.path.exists(p): return p
    return None


def build(source, name=None, icon=None, out=None, allow=()):
    import f3x, build_f3x
    stem = os.path.splitext(os.path.basename(source))[0]
    out = out or os.path.join(ROOT, "build", "f3x", stem + ".f3x")
    errors, warns = audit(source, allow)
    for w in warns: print("  warning:", w)
    if errors:
        for e in errors: print("  ERROR:", e, file=sys.stderr)
        return 1
    args = [source, out] + (["--name", name] if name else [])
    icon = icon or default_icon(source)
    if icon: args += ["--icon", icon]
    rc = build_f3x.main(args)
    if rc: return rc
    return check(out)


def check(path):
    import f3x
    data = open(path, "rb").read()
    try: d = f3x.parse(data)
    except f3x.Error as e: print("  ERROR: %s: %s" % (path, e), file=sys.stderr); return 1
    img = len(d["image"])
    print("  ok   %s: name %r, %d bytes (image %d / %d, %d relocations, App at +%#x), firmware %s, crc32 %08x" % (
        rel(path), d["name"], len(data), img, f3x.MAX_IMAGE, len(d["relocs"]), d["app_off"], "R390XXU0AZA3", zlib.crc32(data) & 0xffffffff))
    if img > 24 * 1024: print("  warning: the image is over 24 KB; near-32 KB images are untested on a watch (knowledge/platform-memory.md)")
    return 0


def new(app_id, name):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,23}", app_id): sys.exit("error: the id must be a C identifier in lower case (a-z, 0-9, _), at most 24 characters")
    name = name or app_id.replace("_", " ").title()
    if not (1 <= len(name) <= 23 and all(32 <= ord(c) < 127 for c in name)): sys.exit("error: the name must be 1 to 23 printable ASCII characters")
    d = os.path.join(ROOT, "apps", app_id); src = os.path.join(d, app_id + ".c")
    if os.path.exists(src): sys.exit("error: %s exists" % rel(src))
    magic = "0x%08x" % (zlib.crc32(app_id.encode()) & 0xffffffff)
    t = open(os.path.join(ROOT, "tools", "templates", "app.c.tmpl"), encoding="utf-8").read()
    for k, v in {"FILE": "apps/%s/%s.c" % (app_id, app_id), "NAME": name, "ID": app_id, "UPPER": app_id.upper(), "TYPE": "".join(p.title() for p in app_id.split("_")) + "App",
                 "PATH": "/user/%s.sav" % app_id, "MAGIC": magic}.items():
        t = t.replace("{{%s}}" % k, v)
    os.makedirs(d, exist_ok=True); open(src, "w", encoding="utf-8", newline="\n").write(t)
    print("created %s (put a 64 x 64 icon.png with transparency next to it for a custom icon)\nnext: python tools/f3x.py build %s" % (rel(src), rel(src)))
    return 0


def doctor():
    ok = True
    tc = find_toolchain()
    if tc:
        v = subprocess.run(["arm-none-eabi-gcc", "--version"], capture_output=True, text=True).stdout.splitlines()[0]; print("ok   toolchain: %s (%s)" % (v, tc))
    else: ok = False; print("FAIL toolchain: arm-none-eabi-gcc not found (install Arm GNU Toolchain, or set ARM_GNU_BIN)")
    print("ok   python %s with numpy and Pillow (%s)" % (sys.version.split()[0], sys.executable))
    kbc = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "kb_build.py"), "--check"], capture_output=True, text=True)
    print(("ok   " if kbc.returncode == 0 else "FAIL ") + kbc.stdout.strip()); ok &= kbc.returncode == 0
    img = os.path.join(ROOT, "local", "re", "main-hubtest.bin")
    print(("ok   " if os.path.exists(img) else "info ") + "emulator image local/re/main-hubtest.bin %s (knowledge/emulator.md)" % ("present" if os.path.exists(img) else "absent: emulator tests will SKIP"))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0]); sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor")
    n = sub.add_parser("new"); n.add_argument("id"); n.add_argument("name", nargs="?")
    b = sub.add_parser("build"); b.add_argument("source", nargs="?"); b.add_argument("--all", action="store_true"); b.add_argument("--name"); b.add_argument("--icon"); b.add_argument("--out")
    b.add_argument("--allow", action="append", default=[], type=lambda s: int(s, 16))
    a = sub.add_parser("audit"); a.add_argument("source"); a.add_argument("--allow", action="append", default=[], type=lambda s: int(s, 16))
    c = sub.add_parser("check"); c.add_argument("file")
    x = ap.parse_args(argv)
    if x.cmd == "new": return new(x.id, x.name)
    ensure_python()
    if x.cmd == "check": return check(x.file)
    if not find_toolchain() and x.cmd != "doctor": sys.exit("error: arm-none-eabi-gcc not found (python tools/f3x.py doctor)")
    if x.cmd == "doctor": return doctor()
    if x.cmd == "audit":
        e, w = audit(x.source, set(x.allow)); [print("  warning:", s) for s in w]; [print("  ERROR:", s, file=sys.stderr) for s in e]; return 1 if e else 0
    if x.all:
        srcs = sorted(glob.glob(os.path.join(ROOT, "apps", "*", "*.c"))) + sorted(glob.glob(os.path.join(ROOT, "src", "watch", "apps", "*.c")))
        bad = [s for s in srcs if build(s, allow=set(x.allow))]
        print("built %d of %d apps" % (len(srcs) - len(bad), len(srcs))); return 1 if bad else 0
    if not x.source: ap.error("give a source file or --all")
    return build(os.path.abspath(x.source), x.name, x.icon, x.out, set(x.allow))


if __name__ == "__main__": sys.exit(main())
