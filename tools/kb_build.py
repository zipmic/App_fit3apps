# SPDX-License-Identifier: Apache-2.0
"""kb_build.py: regenerate knowledge/functions.csv and knowledge/functions.md from the authoritative sources.

    python -I tools/kb_build.py            # rewrite both files
    python -I tools/kb_build.py --check    # exit 1 if they are out of date (for CI / pre-commit)

Inputs (never edited by this script):
  docs/symbols.csv                      the toolkit's address table (authoritative)
  src/watch/ui.h                        the macros apps call: signatures, and the hardware-proven set
  src/watch/hub.c, kbd.c, apps/*.c      which macros code that runs on the watch actually uses
  src/emu/*.py                          addresses the emulator tests exercise
  knowledge/sources/extra_symbols.csv   curated addresses from issues, PRs and other repositories

Evidence tiers (column `tier`, strongest first):
  HW          used by toolkit code that docs/status.md reports working on a watch
  HW-3P       reported working on a watch by a third party (issue, PR, other repository); not reproduced by the toolkit
  EMU         run by the toolkit's emulator tests (real firmware code in Unicorn), plus disassembly
  DISASM      read in the disassembly (symbols.csv 'verified' or 'likely')
  DISASM-3P   read in the disassembly by a third party
  UNVERIFIED  hypothesis
No address is invented here: every row comes from one of the inputs."""
import csv, io, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FW = "R390XXU0AZA3"
P = lambda *a: os.path.join(ROOT, *a)


def read(path): return open(path, encoding="utf-8").read()


def ui_macros():
    """address -> (macro name, signature) for every `#define name(args) F(addr, ret, (types))(...)` in ui.h"""
    out = {}
    for m in re.finditer(r"#define (\w+)\([^)]*\)\s+F\((0x[0-9a-f]+),\s*([^,]+?),\s*\(", read(P("src/watch/ui.h"))):
        name, addr, ret = m.groups(); text = read(P("src/watch/ui.h")); i = m.end(); depth = 1; j = i
        while depth: depth += {"(": 1, ")": -1}.get(text[j], 0); j += 1      # the argument-type list may hold function-pointer types
        args = text[i:j - 1].strip()
        out.setdefault(int(addr, 16), (name, "%s %s(%s)" % (ret.strip(), name, args or "void")))
    # set_pad_all expands to four setters
    for a in (0x2c27d500, 0x2c27d50a, 0x2c27d514, 0x2c27d51e): out.setdefault(a, ("set_pad_all", "void set_pad_all(lv_obj_t *, i32)  (4 calls)"))
    # data macros, e.g. ROBOTO_MEDIUM(i) reading the font table; apps use them through aliases (FT_SMALL = ROBOTO_MEDIUM(8))
    text = read(P("src/watch/ui.h"))
    for m in re.finditer(r"#define (\w+)(\([^)]*\))?\s+\(?\*\(([^)]*)\)\s*\((0x2[0-9a-f]{7})", text):
        name, params, ctype, addr = m.groups(); out.setdefault(int(addr, 16), (name, "%s read through %s%s" % (ctype.strip(), name, params or "")))
    return out


def aliases(macro):
    """macro and the ui.h macros defined in terms of it (FT_SMALL for ROBOTO_MEDIUM)"""
    return [macro] + re.findall(r"#define (\w+)\s+%s\b" % re.escape(macro), read(P("src/watch/ui.h")))


def usage(macro):
    """first file:line of watch code that uses the macro (the code docs/status.md reports working on a watch)"""
    files = ["src/watch/apps/%s" % f for f in sorted(os.listdir(P("src/watch/apps"))) if f.endswith(".c")] + ["src/watch/hub.c", "src/watch/kbd.c", "src/watch/ui.h"]
    names = aliases(macro)
    for f in files:
        for i, line in enumerate(read(P(f)).splitlines(), 1):
            if line.lstrip().startswith("#define"): continue
            if any(re.search(r"\b%s\(" % re.escape(n), line) if n == macro else re.search(r"\b%s\b" % re.escape(n), line) for n in names):
                return "%s:%d" % (f, i)
    return ""


AREAS = [  # (regex on the name, area); first match wins
    (r"sos", "DANGER-sos"), (r"^sensor|step_|imu|hr_", "sensors"), (r"motor", "vibration"),
    (r"batt|power_ctrl|charg", "battery-power"), (r"rtc|tick|^os_|osThread|osDelay|wdt|thread|msg_post", "time-rtos"),
    (r"bright|screen_off|keepalive|timeout|idle_return|display|^disp_|lcd", "display-power"),
    (r"^kv", "settings-kv"), (r"^fs_|yaffs|mkdir|lv_fs|unzip", "storage"), (r"malloc|app_free|lv_mem|heap|memset|memcpy|_lv_ll", "memory"),
    (r"lv_anim|lv_timer|_lv_timer", "timers-animation"), (r"indev|touch|gesture|sidekey|key", "input"),
    (r"reply|notice|phone_linked|send_reply|ble_|l2cap|btm_|btif|bt_|cam_|proto_", "bluetooth-notifications"),
    (r"lv_style|set_style|style_|lv_theme", "lvgl-style"),
    (r"lv_label|lv_img|lv_btn|lv_switch|lv_slider|lv_roller|lv_bar|lv_line|lv_checkbox|lv_dropdown|lv_chart", "lvgl-widgets"),
    (r"lv_obj|lv_event|event_send|obj_del|lv_scr|lv_init|lv_disp", "lvgl-core"),
    (r"font|language|res_|text_|img_decoder|lv_img_src|img_cf|lv_font|applist", "resources-ui-text"),
    (r"^wm_|app_record|ui_gesture", "window-manager"), (r"topic", "system"),
    (r"^app_|settings_|stopwatch|alarm|flashlight|^ui_|radio_list|log_printf", "stock-ui-internals"),
]
AREA_ALIAS = {"bluetooth": "bluetooth-notifications", "notifications": "bluetooth-notifications", "rtos": "time-rtos"}
NEVER = r"fs_remove_tree|sos_|os_delay_ms|osDelay|wdt_|unzip_file|reply_list_add|reply_list_write|^yaffs_(mount|mkdir|open|read|write|close)|fs_init|lv_init|ui_init|disp_init|lv_timer_handler|_lv_timer_core_init|touch_ring|touch_sys|touch_panel_read|touch_indev_init|lvgl_ui_task|language_set|set_language|kv_write|kvb_write|msg_post|btif_disconnect"
HUB_ONLY = r"^wm_open|wm_set_current|ui_gesture_consume|^wm_|lv_scr_load|app_record|applist"
CAUTION = r"kv_read|kvb_read|power_ctrl|bright|screen_off_disabled|set_screen|motor_cycle|motor_count|sensor_subscribe|sensor_set_rate|osThreadNew|lv_anim|lv_label_set_text_fmt|fs_write|fs_fopen|f_open|fs_unlink|fs_rename|mkdir_p|notice|send_reply|proto_queue|l2cap|bt_thread|btm_conn|stop_sniff|cam_|topic_|step_|wm_handoff|lv_obj_del|lv_obj_clean"


def area_of(name):
    n = name.lower()
    for rx, a in AREAS:
        if re.search(rx, n): return a
    return "other"


def safety_of(name, kind, tier):
    if kind != "func": return "data-read-only"
    if re.search(NEVER, name): return "never"
    if re.search(HUB_ONLY, name): return "hub-only"
    if re.search(CAUTION, name): return "caution"
    if tier == "HW": return "app"
    if area_of(name) == "stock-ui-internals": return "internal"
    return "research"


def build():
    ui = ui_macros(); emu = set(int(a, 16) for a in re.findall(r"\b0x2c[0-9a-f]{6}\b", "".join(read(P("src/emu", f)) for f in os.listdir(P("src/emu")) if f.endswith(".py"))))
    rows = {}
    for r in csv.DictReader(io.StringIO(read(P("docs/symbols.csv")))):
        a = int(r["address"], 16); conf = r["confidence"]
        macro = ui.get(a); use = usage(macro[0]) if macro else ""
        tier = "HW" if (macro and use) else "EMU" if a in emu else "DISASM" if conf in ("verified", "likely") else "UNVERIFIED"
        key = (a, r["name"])
        if key in rows: continue                                       # symbols.csv lists a few addresses twice under the same name
        rows[key] = dict(address="0x%08x" % a, name=r["name"], kind=r["kind"], signature=macro[1] if macro else "not established (see evidence)",
                         ui_h=macro[0] if macro else "", tier=tier, toolkit_confidence=conf, area=area_of(r["name"]),
                         source="fit3-toolkit docs/symbols.csv" + (" + src/watch/ui.h" if macro else "") + (" + src/emu tests" if a in emu else ""),
                         example=use, evidence=r["evidence"].replace("\n", " "))
    for r in csv.DictReader(io.StringIO(read(P("knowledge/sources/extra_symbols.csv")))):
        a = int(r["address"], 16)
        if any(k[0] == a for k in rows):
            continue                                                  # the toolkit's own entry wins
        macro = ui.get(a); use = usage(macro[0]) if macro else ""
        rows[(a, r["name"])] = dict(address="0x%08x" % a, name=r["name"], kind=r["kind"], signature=r["signature"] or "not established", ui_h=macro[0] if macro else "",
                                    tier=r["tier"], toolkit_confidence="", area=AREA_ALIAS.get(r["area"], r["area"]), source=r["source"], example=use, evidence=(r["purpose"] + ". " + r["notes"]).strip(" ."))
    out = sorted(rows.values(), key=lambda d: (d["area"], d["address"], d["name"]))
    for d in out: d["safety"] = safety_of(d["name"], d["kind"], d["tier"]); d["firmware"] = FW
    return out


COLS = ["address", "name", "kind", "area", "tier", "safety", "signature", "ui_h", "example", "source", "toolkit_confidence", "firmware", "evidence"]


def to_csv(rows):
    s = io.StringIO(); w = csv.DictWriter(s, COLS, lineterminator="\n"); w.writeheader(); [w.writerow({c: d[c] for c in COLS}) for d in rows]; return s.getvalue()


def to_md(rows):
    cell = lambda t: (t or "").replace("|", "\\|").replace("[", "\\[").replace("\n", " ")       # "TABLE[13](path)" in evidence would render as a link
    by = {}
    for d in rows: by.setdefault(d["area"], []).append(d)
    tiers = {}
    for d in rows: tiers[d["tier"]] = tiers.get(d["tier"], 0) + 1
    L = ["# Firmware functions and data, R390XXU0AZA3", "",
         "Generated by `tools/kb_build.py` from `docs/symbols.csv`, `src/watch/ui.h`, the emulator tests and `knowledge/sources/extra_symbols.csv`. **Do not edit by hand**; the CSV next to it has the same rows plus the full evidence.",
         "", "Rows: %d. Tiers: %s." % (len(rows), ", ".join("%s %d" % (k, tiers[k]) for k in ("HW", "HW-3P", "EMU", "DISASM", "DISASM-3P", "UNVERIFIED") if k in tiers)), "",
         "Tier: **HW** used by toolkit code reported working on a watch; **HW-3P** reported on a watch by a third party; **EMU** exercised by the toolkit emulator tests; **DISASM** read in the disassembly; **DISASM-3P** read by a third party; **UNVERIFIED** hypothesis.",
         "Safety: **app** fine for apps (as ui.h uses it); **caution** usable with the caveats in the evidence and the topic pages; **hub-only** belongs to the hub/window manager; **internal** stock UI code (reference only); **research** not yet used by any app; **never** destructive, blocking or safety-critical.",
         "", "Every address is valid for **%s only**." % FW, ""]
    L += ["## Areas", ""] + ["- [%s](#%s) (%d)" % (a, a.lower(), len(by[a])) for a in sorted(by)] + [""]
    for a in sorted(by):
        L += ["## %s" % a, "", "| Address | Name | Tier | Safety | Signature | Example / evidence |", "|---|---|---|---|---|---|"]
        for d in by[a]:
            ev = d["example"] or d["evidence"]
            L.append("| `%s` | %s | %s | %s | %s | %s |" % (d["address"], cell(d["name"]), d["tier"], d["safety"], cell("`%s`" % d["signature"] if d["signature"] and not d["signature"].startswith("not established") else d["signature"]), cell(ev[:160] + ("…" if len(ev) > 160 else ""))))
        L.append("")
    return "\n".join(L)


def main():
    rows = build(); files = {P("knowledge/functions.csv"): to_csv(rows), P("knowledge/functions.md"): to_md(rows)}
    if "--check" in sys.argv:
        stale = [f for f, t in files.items() if not os.path.exists(f) or read(f) != t]
        print("out of date: " + ", ".join(stale) if stale else "knowledge base up to date"); return 1 if stale else 0
    for f, t in files.items(): open(f, "w", encoding="utf-8", newline="\n").write(t)
    print("wrote %d rows to knowledge/functions.csv and knowledge/functions.md" % len(rows)); return 0


if __name__ == "__main__": sys.exit(main())
