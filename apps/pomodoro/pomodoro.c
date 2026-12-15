/* SPDX-License-Identifier: Apache-2.0 */
/* apps/pomodoro/pomodoro.c: Pomodoro. Focus 25 min, short break 5, a long break 15 after every 4th focus (all adjustable).
 *
 * - Start / Pause / Resume, Skip (next phase; a skipped focus does not count). Hold the card: settings (minutes, "Alarm if closed", Reset).
 * - Time is never counted down: the phase's start is saved as a timestamp (rtc_get_seconds, with lv_tick_get as a fallback) in /user/pomodoro.sav and the rest is computed on every
 *   timer call and on every open. So it is right after the screen was off, after leaving the app and after reopening it (knowledge/background.md).
 * - At the end with the app open: a strong buzz (motor_once(4, 1)) and the next phase is ready.
 * - "Alarm if closed" (on by default): each running phase also asks the watch's own Timer service for a countdown (timer_svc_add). The firmware rings it with the stock Timer alert
 *   when the app is closed or the screen is off; nothing of this app runs then. Pause, Skip, Reset and an end seen in the app remove it again (timer_svc_delete); the service rings one
 *   second after the end, the app sees the end first, so with the app open and the screen on only the app buzzes. The tier of these calls is DISASM: see knowledge/background.md.
 * Nothing of the app runs after destroy: it deletes its one timer and registers nothing else. */
#include "ui.h"

/* knowledge/functions.csv, own disassembly (tier DISASM) */
#define rtc_get_seconds() F(0x2c0cbac8, u32, (void))()
#define timer_svc_add(sec) F(0x2c0ff44c, u32, (u32))(sec)
#define timer_svc_delete(id) F(0x2c0ff560, u32, (u32))(id)

#define PO_PATH "/user/pomodoro.sav"
#define PO_MAGIC 0x314f4d50u                                      /* "PMO1" */
#define PO_TICK_MS 500
enum { PH_FOCUS, PH_SHORT, PH_LONG };
enum { ST_IDLE, ST_RUN, ST_PAUSE };
#define C_FOCUS 0xfb08                                            /* tomato */
#define C_REST 0x5f0b                                             /* green */

typedef struct {
    u32 magic;
    u8 phase, state, alarm, cycle;                                /* cycle: focus sessions done in this round of 4 */
    u8 focus_min, short_min, long_min, use_rtc;
    u32 start_rtc, start_tick, dur, left;                         /* left: seconds left while paused */
    u32 total, native_id, ended_at;                               /* ended_at: rtc (or tick/1000) of the last end, 0 = none to report */
    u8 ended_phase, ended_closed, pad[2];
} PoFile;
typedef struct {
    PoFile f;
    u32 dirty_t, armed_t; u8 dirty, longpress, armed, settings;
    lv_obj_t *card, *l_phase, *l_time, *l_status, *dot[4], *b_main, *l_main, *b_skip;
    lv_obj_t *ov, *l_set[3], *b_minus[3], *b_plus[3], *b_alarm, *l_alarm, *b_reset, *l_reset, *b_close;
    lv_timer_t *timer;
    char t_phase[TXT_MAX], t_time[TXT_MAX], t_status[TXT_MAX], t_main[TXT_MAX], t_set[3][TXT_MAX], t_alarm[TXT_MAX], t_reset[TXT_MAX];
} Po;

static const char *const PO_PHASE[3] = { "Focus", "Short break", "Long break" };
static const char *const PO_SET[3] = { "Focus", "Short", "Long" };
static const u8 PO_MIN[3] = { 5, 1, 5 }, PO_MAX[3] = { 60, 15, 30 }, PO_STEP[3] = { 5, 1, 5 };

static void po_flush(Po *s) { if (!s->dirty) return; s->dirty = 0; blob_save(PO_PATH, &s->f, sizeof s->f); }
static void po_changed(Po *s) { s->dirty = 1; s->dirty_t = lv_tick_get(); }
static u8 *po_min(Po *s, u32 i) { return i == 0 ? &s->f.focus_min : i == 1 ? &s->f.short_min : &s->f.long_min; }
static u32 po_phase_secs(Po *s, u32 ph) { return (u32)*po_min(s, ph) * 60u; }

/* "now" in seconds from the clock the phase was started with */
static u32 po_now(Po *s) { return s->f.use_rtc ? rtc_get_seconds() : lv_tick_get() / 1000u; }
static u32 po_left(Po *s) {
    if (s->f.state == ST_PAUSE) return s->f.left;
    if (s->f.state != ST_RUN) return po_phase_secs(s, s->f.phase);
    u32 now = po_now(s), start = s->f.use_rtc ? s->f.start_rtc : s->f.start_tick / 1000u;
    if (now < start) return s->f.dur;                             /* the clock went back (time or zone changed): show the full phase rather than garbage */
    u32 el = now - start; return el >= s->f.dur ? 0 : s->f.dur - el;
}
static void po_native_cancel(Po *s) { if (s->f.native_id) { timer_svc_delete(s->f.native_id); s->f.native_id = 0; } }
static void po_native_arm(Po *s, u32 secs) { po_native_cancel(s); if (s->f.alarm && secs) s->f.native_id = timer_svc_add(secs); }

static void po_run(Po *s, u32 secs_left) {                        /* start or resume with secs_left of s->f.dur */
    u32 r = rtc_get_seconds();
    s->f.use_rtc = r != 0;
    s->f.start_rtc = r - (s->f.dur - secs_left); s->f.start_tick = lv_tick_get() - (s->f.dur - secs_left) * 1000u;
    s->f.state = ST_RUN; s->f.ended_at = 0;
    po_native_arm(s, secs_left);
}
static void po_next(Po *s, int counted) {                         /* the phase after this one, ready to start */
    if (s->f.phase == PH_FOCUS) {
        if (counted) { s->f.total++; s->f.cycle++; }
        s->f.phase = (counted && s->f.cycle >= 4) ? PH_LONG : PH_SHORT;
    } else {
        if (s->f.phase == PH_LONG) s->f.cycle = 0;
        s->f.phase = PH_FOCUS;
    }
    s->f.state = ST_IDLE; s->f.dur = po_phase_secs(s, s->f.phase); s->f.left = s->f.dur;
}
static void po_end(Po *s, int seen_open) {
    u32 end = s->f.use_rtc ? s->f.start_rtc + s->f.dur : s->f.start_tick / 1000u + s->f.dur, now = po_now(s);
    /* seen late (the screen was off, LVGL timers did not run): if the firmware's alarm was set it has rung, so no second buzz now */
    if (seen_open && s->f.native_id && now >= end && now - end > 2u) seen_open = 0;
    po_native_cancel(s);                                          /* seen in the app: the app buzzes; ended while closed: it has rung already (or will not), nothing to keep */
    s->f.ended_phase = s->f.phase; s->f.ended_closed = (u8)!seen_open;
    s->f.ended_at = end;
    po_next(s, 1); po_changed(s);
    if (seen_open) motor_once(4, 1);
}

static char *po_mmss(char *b, u32 secs) { b = putn(b, secs / 60u, 1); b = put(b, ":"); return putn(b, secs % 60u, 2); }
static void po_render(Po *s) {
    char b[TXT_MAX], *e; u32 left = po_left(s);
    set_txt(s->l_phase, s->t_phase, PO_PHASE[s->f.phase]);
    set_text_color(s->l_phase, s->f.phase == PH_FOCUS ? C_FOCUS : C_REST);
    po_mmss(b, left); set_txt(s->l_time, s->t_time, b);
    if (s->f.state == ST_RUN) set_txt(s->l_status, s->t_status, s->f.native_id ? "Running, alarm set" : "Running");
    else if (s->f.state == ST_PAUSE) set_txt(s->l_status, s->t_status, "Paused");
    else if (s->f.ended_at) {
        u32 now = po_now(s), ago = now >= s->f.ended_at ? now - s->f.ended_at : 0;
        if (s->f.ended_closed && ago >= 60u) { e = put(b, s->f.ended_phase == PH_FOCUS ? "Focus ended " : "Break ended "); e = fmt_short(e, ago); put(e, " ago"); }
        else put(b, s->f.ended_phase == PH_FOCUS ? "Focus done!" : "Break over");
        set_txt(s->l_status, s->t_status, b);
    } else set_txt(s->l_status, s->t_status, "Hold card: settings");
    for (u32 i = 0; i < 4; i++) set_bg_color(s->dot[i], i < s->f.cycle ? C_FOCUS : C_LINE);
    set_txt(s->l_main, s->t_main, s->f.state == ST_RUN ? "Pause" : s->f.state == ST_PAUSE ? "Resume" : "Start");
    for (u32 i = 0; i < 3; i++) { e = put(b, PO_SET[i]); e = put(e, " "); e = putn(e, *po_min(s, i), 1); put(e, " min"); set_txt(s->l_set[i], s->t_set[i], b); }
    set_txt(s->l_alarm, s->t_alarm, s->f.alarm ? "On" : "Off");
    set_bg_color(s->b_alarm, s->f.alarm ? C_BTN : C_BTN_OFF);
    set_txt(s->l_reset, s->t_reset, s->armed ? "Sure?" : "Reset");
    set_bg_color(s->b_reset, s->armed ? C_WARN : C_BTN);
}
static void po_settings(Po *s, int on) { s->settings = (u8)on; s->armed = 0; if (on) lv_obj_clear_flag(s->ov, FL_HIDDEN); else lv_obj_add_flag(s->ov, FL_HIDDEN); }

static void po_card_ev(lv_event_t *e) {
    Po *s = (Po *)lv_event_get_user_data(e); u32 code = lv_event_get_code(e);
    if (code == EV_PRESSED) { s->longpress = 0; return; }
    if (code == EV_LONG_PRESSED) { if (!s->settings) { s->longpress = 1; po_settings(s, 1); motor_once(1, 1); po_render(s); } return; }
    if (code == EV_CLICKED) s->longpress = 0;                      /* the release that ends the hold: nothing else happens on the card */
}
static void po_click(lv_event_t *e) {
    Po *s = (Po *)lv_event_get_user_data(e); lv_obj_t *t = lv_event_get_target(e);
    if (lv_event_get_code(e) != EV_CLICKED) return;
    if (t == s->b_main) {
        if (s->f.state == ST_RUN) { s->f.left = po_left(s); s->f.state = ST_PAUSE; po_native_cancel(s); }
        else if (s->f.state == ST_PAUSE) po_run(s, s->f.left);
        else { s->f.dur = po_phase_secs(s, s->f.phase); po_run(s, s->f.dur); }
    } else if (t == s->b_skip) { po_native_cancel(s); s->f.ended_at = 0; po_next(s, 0); }
    else if (t == s->b_close) po_settings(s, 0);
    else if (t == s->b_alarm) { s->f.alarm = (u8)!s->f.alarm; if (s->f.state == ST_RUN) po_native_arm(s, po_left(s)); }
    else if (t == s->b_reset) {
        if (!s->armed) { s->armed = 1; s->armed_t = lv_tick_get(); motor_once(1, 1); po_render(s); return; }
        po_native_cancel(s); s->f.phase = PH_FOCUS; s->f.state = ST_IDLE; s->f.cycle = 0; s->f.ended_at = 0; s->armed = 0;
        s->f.dur = po_phase_secs(s, PH_FOCUS); po_settings(s, 0);
    } else {
        for (u32 i = 0; i < 3; i++) {
            u8 *m = po_min(s, i);
            if (t == s->b_minus[i] && *m > PO_MIN[i]) *m = (u8)(*m - PO_STEP[i]);
            else if (t == s->b_plus[i] && *m < PO_MAX[i]) *m = (u8)(*m + PO_STEP[i]);
            else continue;
            if (s->f.state == ST_IDLE && s->f.phase == i) s->f.dur = po_phase_secs(s, i);   /* a running or paused phase keeps its length */
        }
    }
    motor_once(1, 1); po_changed(s); po_render(s);
}
static void po_tick(lv_timer_t *t) {
    Po *s = (Po *)timer_user_data(t); u32 now = lv_tick_get();
    if (s->f.state == ST_RUN && !po_left(s)) po_end(s, 1);
    if (s->armed && now - s->armed_t > 2500u) s->armed = 0;
    if (s->dirty && now - s->dirty_t > 3000u) po_flush(s);
    po_render(s);
}

static lv_obj_t *po_small_pill(lv_obj_t *p, i32 x, i32 y, i32 w, const char *txt, lv_obj_t **lab, Po *s) { return mk_pill(p, x, y, w, txt, lab, po_click, s); }
static int po_valid(const PoFile *f) {
    if (f->magic != PO_MAGIC || f->phase > PH_LONG || f->state > ST_PAUSE || f->alarm > 1 || f->cycle > 4 || f->use_rtc > 1 || f->ended_phase > PH_LONG) return 0;
    for (u32 i = 0; i < 3; i++) {
        u8 m = i == 0 ? f->focus_min : i == 1 ? f->short_min : f->long_min;
        if (m < PO_MIN[i] || m > PO_MAX[i]) return 0;
    }
    return f->dur <= 3600u && f->left <= f->dur;
}
static void *po_create(lv_obj_t *root) {
    Po *s = (Po *)app_malloc(sizeof(Po)); if (!s) return 0;
    fill8(s, 0, sizeof(Po));
    if (!blob_load(PO_PATH, &s->f, sizeof s->f) || !po_valid(&s->f)) {
        fill8(&s->f, 0, sizeof s->f); s->f.magic = PO_MAGIC; s->f.alarm = 1; s->f.focus_min = 25; s->f.short_min = 5; s->f.long_min = 15; s->f.dur = 25u * 60u;
    }
    if (s->f.state == ST_RUN && !po_left(s)) po_end(s, 0);        /* it ended while the app was closed */

    mk_text(root, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "Pomodoro");
    s->card = mk_box(root, 1, 42, 254, 240, 26, C_CARD);
    lv_obj_add_event_cb(s->card, po_card_ev, 0, s);
    s->l_phase = mk_text(s->card, 0, 18, 254, FT_NAME, C_FOCUS, ALIGN_CENTER, "");
    s->l_time = mk_text(s->card, 0, 66, 254, FT_HUGE, C_WHITE, ALIGN_CENTER, "");       /* FT_HUGE: digits and ':' only */
    s->l_status = mk_text(s->card, 0, 168, 254, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    for (u32 i = 0; i < 4; i++) { s->dot[i] = mk_box(s->card, 84 + (i32)i * 24, 206, 14, 14, 7, C_LINE); lv_obj_clear_flag(s->dot[i], FL_CLICKABLE); }
    s->b_main = po_small_pill(root, 6, 344, 118, "Start", &s->l_main, s);
    s->b_skip = po_small_pill(root, 132, 344, 118, "Skip", 0, s);

    s->ov = mk_box(root, 0, 0, SCREEN_W, SCREEN_H, 0, C_BLACK);
    mk_text(s->ov, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "Settings");
    for (u32 i = 0; i < 3; i++) {
        i32 y = 44 + (i32)i * 64;
        s->l_set[i] = mk_text(s->ov, 10, y + 14, 140, FT_SMALL, C_WHITE, ALIGN_LEFT, "");
        s->b_minus[i] = po_small_pill(s->ov, 146, y, 50, "-", 0, s);
        s->b_plus[i] = po_small_pill(s->ov, 202, y, 50, "+", 0, s);
    }
    mk_text(s->ov, 10, 250, 150, FT_SMALL, C_WHITE, ALIGN_LEFT, "Alarm if closed");
    s->b_alarm = po_small_pill(s->ov, 174, 236, 78, "On", &s->l_alarm, s);
    s->b_reset = po_small_pill(s->ov, 6, 344, 118, "Reset", &s->l_reset, s);
    s->b_close = po_small_pill(s->ov, 132, 344, 118, "Close", 0, s);
    lv_obj_add_flag(s->ov, FL_HIDDEN);

    s->timer = lv_timer_create(po_tick, PO_TICK_MS, s);
    po_render(s);
    return s;
}
static int po_back(void *st) { Po *s = (Po *)st; if (s->settings) { po_settings(s, 0); po_render(s); return 1; } return 0; }
static void po_destroy(void *st) {                                 /* no LVGL calls; the native alarm stays on purpose: it is the firmware's, not this code's */
    Po *s = (Po *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    po_flush(s); app_free(s);
}
APP_EXPORT(pomodoro, "Pomodoro", 0, po_create, po_back, po_destroy)
