/* SPDX-License-Identifier: Apache-2.0 */
/* apps/pomoprobe/pomoprobe.c: Pomo Probe, a 60-second countdown that measures what a Pomodoro app can rely on (knowledge/background.md).
 *
 * - Start: saves the start as two timestamps, the wall clock (rtc_get_seconds) and lv_tick_get, in /user/pomoprobe.sav. Nothing is counted down: the remaining time is always
 *   computed from the saved start, so it is right after the screen was off, after leaving the app and after reopening it.
 * - While the app is open the countdown vibrates once at 0 (motor_once(4, 1)). Opened after the end without having vibrated, it says "Ended while closed" and how long ago.
 * - "RTC left" and "Tick left" are the same countdown from the two clocks: if lv_tick_get stopped while the watch slept, "Tick left" is higher than "RTC left".
 * - "Max gap" is the longest time between two calls of the app's 250 ms LVGL timer: with the screen off, a gap as long as the screen was off means LVGL timers did not run.
 * - "Opens" / "Closes" count create and destroy, to see which actions close the app.
 * - "Native": asks the watch's own Timer service for a 60 s timer (timer_svc_add, tier DISASM): it is checked and rung by the firmware, so it should ring with the app closed.
 *   It shows in the stock Timer app; stop or dismiss it there. One per start.
 * - Reset: stops the countdown and clears the measurements.
 * Nothing runs after the app is closed: destroy deletes the only timer, and no callback into this code is left anywhere. */
#include "ui.h"

/* knowledge/functions.csv, own disassembly (tier DISASM) */
#define rtc_get_seconds() F(0x2c0cbac8, u32, (void))()
#define timer_svc_add(sec) F(0x2c0ff44c, u32, (u32))(sec)

#define PP_PATH "/user/pomoprobe.sav"
#define PP_MAGIC 0x31425050u                                      /* "PPB1" */
#define PP_DUR 60u                                                /* seconds */
#define PP_TICK_MS 250

typedef struct {
    u32 magic;
    u32 running, start_rtc, start_tick, buzzed;                   /* buzzed: 0 not yet, 1 vibrated in the app, 2 ended while closed */
    u32 max_gap, opens, closes, buzzes, native_id, native_rtc;
} PpFile;
typedef struct {
    PpFile f;
    u32 last_cb, dirty_t, rtc_now; u8 dirty, pad[3];                 /* rtc_now: read once per tick, tap or open */
    lv_obj_t *l_big, *l_status, *l_rtc, *l_tick, *l_gap, *l_count, *b_start, *l_start, *b_native, *l_native;
    lv_timer_t *timer;
    char t_big[TXT_MAX], t_status[TXT_MAX], t_rtc[TXT_MAX], t_tick[TXT_MAX], t_gap[TXT_MAX], t_count[TXT_MAX], t_start[TXT_MAX], t_native[TXT_MAX];
} Pp;

static void pp_flush(Pp *s) { if (!s->dirty) return; s->dirty = 0; blob_save(PP_PATH, &s->f, sizeof s->f); }
static void pp_changed(Pp *s) { s->dirty = 1; s->dirty_t = lv_tick_get(); }

/* seconds left from each clock; the RTC is the authority when it answers */
static u32 pp_rtc_elapsed(Pp *s) { u32 now = s->rtc_now; return (now && s->f.start_rtc && now >= s->f.start_rtc) ? now - s->f.start_rtc : 0xffffffffu; }
static u32 pp_tick_elapsed(Pp *s) { return (lv_tick_get() - s->f.start_tick) / 1000u; }
static u32 pp_elapsed(Pp *s) { u32 r = pp_rtc_elapsed(s); return r != 0xffffffffu ? r : pp_tick_elapsed(s); }
static u32 pp_left(u32 elapsed) { return elapsed >= PP_DUR ? 0 : PP_DUR - elapsed; }

static void pp_render(Pp *s) {
    char b[TXT_MAX], *e; u32 el = s->f.running ? pp_elapsed(s) : 0, left = s->f.running ? pp_left(el) : PP_DUR, re = s->f.running ? pp_rtc_elapsed(s) : 0;
    fmt_dur(b, left); set_txt(s->l_big, s->t_big, b);
    if (!s->f.running) set_txt(s->l_status, s->t_status, "Ready");
    else if (left) set_txt(s->l_status, s->t_status, "Running");
    else if (s->f.buzzed == 2) { e = put(b, "Missed, ended "); e = fmt_short(e, el - PP_DUR); put(e, " ago"); set_txt(s->l_status, s->t_status, b); }
    else set_txt(s->l_status, s->t_status, "Done");
    e = put(b, "RTC left ");
    if (!s->f.running) put(e, "-"); else if (re == 0xffffffffu) put(e, "n/a"); else { e = putn(e, pp_left(re), 1); put(e, " s"); }
    set_txt(s->l_rtc, s->t_rtc, b);
    e = put(b, "Tick left "); if (!s->f.running) put(e, "-"); else { e = putn(e, pp_left(pp_tick_elapsed(s)), 1); put(e, " s"); }
    set_txt(s->l_tick, s->t_tick, b);
    e = put(b, "Max gap "); e = putn(e, s->f.max_gap / 1000u, 1); e = put(e, "."); e = putn(e, s->f.max_gap % 1000u / 100u, 1); put(e, " s");
    set_txt(s->l_gap, s->t_gap, b);
    e = put(b, "Opens "); e = putn(e, s->f.opens, 1); e = put(e, " Closes "); e = putn(e, s->f.closes, 1); e = put(e, " Buzz "); putn(e, s->f.buzzes, 1);
    set_txt(s->l_count, s->t_count, b);
    set_txt(s->l_start, s->t_start, s->f.running ? "Reset" : "Start");
    set_txt(s->l_native, s->t_native, s->f.native_id ? "Native set" : "Native");
    set_bg_color(s->b_native, s->f.native_id ? C_BTN_OFF : C_BTN);
}
static void pp_check_end(Pp *s) {
    if (!s->f.running || s->f.buzzed || pp_left(pp_elapsed(s))) return;
    s->f.buzzed = 1; s->f.buzzes++; motor_once(4, 1); pp_changed(s);
}
static void pp_click(lv_event_t *e) {
    Pp *s = (Pp *)lv_event_get_user_data(e); lv_obj_t *t = lv_event_get_target(e);
    if (lv_event_get_code(e) != EV_CLICKED) return;
    s->rtc_now = rtc_get_seconds();
    if (t == s->b_start) {
        if (s->f.running) {                                        /* Reset: the measurements start again too */
            u32 opens = s->f.opens; fill8(&s->f, 0, sizeof s->f); s->f.magic = PP_MAGIC; s->f.opens = opens;
        } else {
            s->f.running = 1; s->f.buzzed = 0; s->f.start_rtc = s->rtc_now; s->f.start_tick = lv_tick_get(); s->f.native_id = 0;
        }
        motor_once(1, 1); pp_changed(s);
    } else if (t == s->b_native) {
        if (!s->f.native_id) { s->f.native_id = timer_svc_add(PP_DUR); s->f.native_rtc = s->rtc_now; if (!s->f.native_id) s->f.native_id = 0xffffffffu; motor_once(1, 1); pp_changed(s); }
    }
    pp_render(s);
}
static void pp_tick(lv_timer_t *t) {
    Pp *s = (Pp *)timer_user_data(t); u32 now = lv_tick_get(), gap = now - s->last_cb;
    s->last_cb = now; s->rtc_now = rtc_get_seconds();
    if (gap > s->f.max_gap) { s->f.max_gap = gap; pp_changed(s); }
    pp_check_end(s);
    if (s->dirty && now - s->dirty_t > 3000u) pp_flush(s);
    pp_render(s);
}
static void *pp_create(lv_obj_t *root) {
    Pp *s = (Pp *)app_malloc(sizeof(Pp)); if (!s) return 0;
    fill8(s, 0, sizeof(Pp));
    if (!blob_load(PP_PATH, &s->f, sizeof s->f) || s->f.magic != PP_MAGIC || s->f.running > 1 || s->f.buzzed > 2) { fill8(&s->f, 0, sizeof s->f); s->f.magic = PP_MAGIC; }
    s->f.opens++; pp_changed(s); s->rtc_now = rtc_get_seconds();
    if (s->f.running && !s->f.buzzed && !pp_left(pp_elapsed(s))) s->f.buzzed = 2;    /* it ended while the app was closed: nothing could vibrate */

    mk_text(root, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "Pomo Probe");
    lv_obj_t *card = mk_box(root, 1, 42, 254, 148, 26, C_CARD);
    s->l_big = mk_text(card, 0, 10, 254, FT_HUGE, C_WHITE, ALIGN_CENTER, "");           /* FT_HUGE: digits and ':' only */
    s->l_status = mk_text(card, 0, 110, 254, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    s->l_rtc = mk_text(root, 0, 204, SCREEN_W, FT_SMALL, C_WHITE, ALIGN_CENTER, "");
    s->l_tick = mk_text(root, 0, 232, SCREEN_W, FT_SMALL, C_WHITE, ALIGN_CENTER, "");
    s->l_gap = mk_text(root, 0, 260, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    s->l_count = mk_text(root, 0, 288, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    s->b_start = mk_pill(root, 6, 344, 118, "Start", &s->l_start, pp_click, s);
    s->b_native = mk_pill(root, 132, 344, 118, "Native", &s->l_native, pp_click, s);
    s->last_cb = lv_tick_get();
    s->timer = lv_timer_create(pp_tick, PP_TICK_MS, s);
    pp_render(s);
    return s;
}
static int pp_back(void *st) { (void)st; return 0; }
static void pp_destroy(void *st) {                                 /* no LVGL calls: the widgets are gone. After this nothing of the app may be called. */
    Pp *s = (Pp *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    s->f.closes++; s->dirty = 1; pp_flush(s);
    app_free(s);
}
APP_EXPORT(pomoprobe, "Pomo Probe", 0, pp_create, pp_back, pp_destroy)
