# SPDX-License-Identifier: Apache-2.0
"""make_variants.py: builds what the Android app carries instead of a firmware package: our loader in a few variants, the app-list icon and the example apps (.f3x). Only our own code ends up here;
the stock package (Samsung's) is never in the APK, the phone patches the user's copy at run time with these loaders (build_package.build).

    python3 -I android/tools/make_variants.py OUT_DIR            # needs arm-none-eabi-gcc, numpy, Pillow and a Roboto TTF (--kb-font), like src/build_firmware.py

OUT_DIR gets loader-<id>.bin, icon.bin, apps/*.f3x and manifest.json (symbols, sizes, labels)."""
import argparse, json, os, subprocess, sys, tempfile
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
SRC = os.path.join(ROOT, "src")
for d in ("", "watch", "assets", "firmware", "f3x"): sys.path.insert(0, os.path.join(SRC, d))
import build_firmware, build_package, mkicon, kblang, build_f3x

WINDOW = 0x2b                                           # World Clock: the one entry verified on a watch
VARIANTS = [                                            # id, label, keyboard layouts (None = no reply keyboard)
    ("plain", "No reply keyboard", None),
    ("en", "Reply keyboard: English", ["en"]),
    ("pl-en", "Reply keyboard: Polish and English", ["pl", "en"]),
    ("all", "Reply keyboard: all %d layouts" % len(kblang.LANGS), list(kblang.LANGS)),
]
APPS = [("tennis", "tennis.c"), ("counter", "counter.c"), ("dice", "dice.c"), ("mars", "mars.c")]


def build(out, kb_font=None):
    os.makedirs(os.path.join(out, "apps"), exist_ok=True); work = tempfile.mkdtemp(prefix="fit3_variants_")
    ttf = kb_font or subprocess.run(["fc-match", "-f", "%{file}", "Roboto:medium"], capture_output=True, text=True).stdout
    if not ttf or not os.path.isfile(ttf): sys.exit("a Roboto TTF with the Polish letters is needed for the keyboard variants: install Roboto or pass --kb-font")
    icon = mkicon.encode(*mkicon.draw("hub")); open(os.path.join(out, "icon.bin"), "wb").write(icon)
    free = build_package.FREE_END - build_package.FREE_START; variants = []
    for vid, label, langs in VARIANTS:
        w = os.path.join(work, vid); os.makedirs(w)
        loader, syms = build_firmware.make_loader(w, WINDOW, [], True, True, True, ttf if langs else None, langs or ["en"])
        open(os.path.join(out, "loader-%s.bin" % vid), "wb").write(loader); used = len(loader) + 16 + len(icon) + 15
        variants.append({"id": vid, "label": label, "file": "loader-%s.bin" % vid, "size": len(loader), "free_used": used, "free": free, "keyboard": langs,
                         "world_create": syms["world_create"] | 1, "world_event": syms["world_event"] | 1,
                         "reply_page": (syms["reply_page"] | 1) if langs else None, "reply_refresh": (syms["reply_refresh"] | 1) if langs else None})
    apps = []
    for kind, src in APPS:
        f = "apps/%s.f3x" % kind
        if build_f3x.main([os.path.join(SRC, "watch", "apps", src), os.path.join(out, f), "--icon-kind", kind]): sys.exit("building %s failed" % src)
        apps.append({"id": kind, "file": f, "size": os.path.getsize(os.path.join(out, f))})
    json.dump({"window": WINDOW, "label": "Application Hub", "icon": "icon.bin", "icon_size": len(icon), "variants": variants, "apps": apps}, open(os.path.join(out, "manifest.json"), "w"), indent=1)
    print("variants:", ", ".join("%s %d B" % (v["id"], v["size"]) for v in variants), "| apps:", ", ".join(a["id"] for a in apps))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0]); ap.add_argument("out"); ap.add_argument("--kb-font"); a = ap.parse_args(); build(a.out, a.kb_font)
