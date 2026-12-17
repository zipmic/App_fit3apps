/* SPDX-License-Identifier: Apache-2.0 */
/* apps/timetimer/timetimer.c: Visual Timer, a countdown a small child can see: a red disc that shrinks and a ring of 24 dots that go out one by one, clockwise from the top.
 *
 * - Drag up / down: 1, 2, 3, 4, 5, 10, 15, 20, 30, 45 or 60 minutes. "Start" starts it.
 * - Running: the disc's area is the time left (diameter = 200 px * sqrt(left / total)), the dots are 24 slices of the time; the time left in digits at the top.
 *   Hold the screen (or swipe back) to stop. The screen is kept on while it runs (up to 60 min).
 * - The end: a full green disc, "Done!", three long buzzes 1.5 s apart; the screen stays on for one more minute. A tap: back to the setting.
 * Times are lv_tick_get differences. The minutes are kept in /user/timetimer.sav. */
#include "ui.h"
#include "../_lib/applib.h"

#define VT_PATH "/user/timetimer.sav"
#define VT_MAGIC 0x31525456u                                      /* "VTR1" */
#define VT_NMIN 11
#define VT_DOTS 24
#define VT_CX 128
#define VT_CY 192
#define VT_D 200
#define VT_DOT 12
#define VT_STEP_PX 28
#define VT_RED 0xe8a4
#define VT_GREEN 0x2e48
#define VT_DONE_AWAKE_MS 60000u

enum { ST_SET, ST_RUN, ST_DONE };
typedef struct { u32 magic, idx; } VtFile;
typedef struct {
    u32 idx, t0, total, end_t, dirty_t, d, dots;
    i32 y0;
    u8 state, buzzes, dirty, longpress, pad[4];
    Awake aw;
    lv_obj_t *surf, *disc, *dot[VT_DOTS], *l_top, *l_num, *l_unit, *l_hint, *b_start;
    lv_timer_t *timer;
    char t_top[TXT_MAX], t_num[TXT_MAX], t_unit[TXT_MAX], t_hint[TXT_MAX];
} Vt;

static const u8 VT_MIN[VT_NMIN] = { 1, 2, 3, 4, 5, 10, 15, 20, 30, 45, 60 };
static const signed char VT_DX[VT_DOTS] = { 0, 29, 56, 79, 97, 108, 112, 108, 97, 79, 56, 29, 0, -29, -56, -79, -97, -108, -112, -108, -97, -79, -56, -29 };
static const signed char VT_DY[VT_DOTS] = { -112, -108, -97, -79, -56, -29, 0, 29, 56, 79, 97, 108, 112, 108, 97, 79, 56, 29, 0, -29, -56, -79, -97, -108 };

static void vt_show(lv_obj_t *o, int on) { if (on) lv_obj_clear_flag(o, FL_HIDDEN); else lv_obj_add_flag(o, FL_HIDDEN); }
static void vt_disc(Vt *s, u32 d, u16 c) {
    s->d = d; vt_show(s->disc, d > 0);
    if (d) { lv_obj_set_size(s->disc, (i32)d, (i32)d); lv_obj_set_pos(s->disc, VT_CX - (i32)d / 2, VT_CY - (i32)d / 2); }
    set_bg_color(s->disc, c);
}
static void vt_dots(Vt *s, u32 n) {                               /* the last n dots (counted clockwise from the top) are on */
    s->dots = n;
    for (u32 i = 0; i < VT_DOTS; i++) vt_show(s->dot[i], i >= VT_DOTS - n);
}
static void vt_screen(Vt *s) {
    int set = s->state == ST_SET, run = s->state == ST_RUN;
    vt_show(s->l_num, set); vt_show(s->l_unit, set || s->state == ST_DONE); vt_show(s->b_start, set);
    if (set) {
        char b[TXT_MAX]; putn(b, VT_MIN[s->idx], 1); set_txt(s->l_num, s->t_num, b);
        set_txt(s->l_unit, s->t_unit, VT_MIN[s->idx] == 1 ? "minute" : "minutes"); set_txt(s->l_top, s->t_top, "Visual Timer");
        set_txt(s->l_hint, s->t_hint, "Drag up / down"); vt_disc(s, VT_D, VT_RED); vt_dots(s, VT_DOTS);
    }
    if (run) set_txt(s->l_hint, s->t_hint, "Hold: stop");
    if (s->state == ST_DONE) { set_txt(s->l_unit, s->t_unit, "Done!"); set_txt(s->l_top, s->t_top, "Visual Timer"); set_txt(s->l_hint, s->t_hint, "Tap: again"); vt_disc(s, VT_D, VT_GREEN); vt_dots(s, 0); }
}
static void vt_set_state(Vt *s, u32 st) {
    s->state = (u8)st;
    if (st == ST_RUN) { s->t0 = lv_tick_get(); s->total = VT_MIN[s->idx] * 60000u; awake_set(&s->aw, 1); }
    if (st == ST_SET) awake_set(&s->aw, 0);
    if (st == ST_DONE) { s->end_t = lv_tick_get(); s->buzzes = 0; }
    vt_screen(s);
}
static void vt_ev(lv_event_t *e) {
    Vt *s = (Vt *)lv_event_get_user_data(e); lv_obj_t *t = lv_event_get_target(e); u32 code = lv_event_get_code(e); i32 x, y;
    if (t == s->b_start) { if (code == EV_CLICKED && s->state == ST_SET) { motor_once(1, 1); vt_set_state(s, ST_RUN); } return; }
    if (code == EV_PRESSED) { s->longpress = 0; touch_xy(&x, &y); s->y0 = y; return; }
    if (code == EV_PRESSING && s->state == ST_SET) {
        touch_xy(&x, &y);
        u32 old = s->idx;
        while (y <= s->y0 - VT_STEP_PX) { s->y0 -= VT_STEP_PX; if (s->idx < VT_NMIN - 1) s->idx++; }
        while (y >= s->y0 + VT_STEP_PX) { s->y0 += VT_STEP_PX; if (s->idx > 0) s->idx--; }
        if (s->idx != old) { s->dirty = 1; s->dirty_t = lv_tick_get(); vt_screen(s); }
        return;
    }
    if (code == EV_LONG_PRESSED && s->state == ST_RUN) { s->longpress = 1; motor_once(1, 1); vt_set_state(s, ST_SET); return; }
    if (code != EV_CLICKED) return;
    if (s->longpress) { s->longpress = 0; return; }
    if (s->state == ST_DONE) vt_set_state(s, ST_SET);
}
static void vt_tick(lv_timer_t *tm) {
    Vt *s = (Vt *)timer_user_data(tm); u32 now = lv_tick_get();
    if (s->state == ST_RUN) {
        u32 el = now - s->t0;
        if (el >= s->total) { motor_once(4, 1); vt_set_state(s, ST_DONE); s->buzzes = 1; }
        else {
            u32 left = s->total - el, l100 = left / 100u, t100 = s->total / 100u;
            u32 d = isqrt(40000u * l100 / t100), n = (VT_DOTS * l100 + t100 - 1u) / t100;
            if (d + 1 < s->d || d > s->d) vt_disc(s, d, VT_RED);
            if (n != s->dots) vt_dots(s, n);
            char b[TXT_MAX]; fmt_dur(b, (left + 999u) / 1000u); set_txt(s->l_top, s->t_top, b);
        }
    }
    if (s->state == ST_DONE) {
        u32 el = now - s->end_t;
        if (s->buzzes < 3 && el >= 1500u * s->buzzes) { s->buzzes++; motor_once(4, 1); }
        if (el >= VT_DONE_AWAKE_MS) awake_set(&s->aw, 0);
    }
    if (s->dirty && now - s->dirty_t > 3000u) { s->dirty = 0; VtFile f; f.magic = VT_MAGIC; f.idx = s->idx; blob_save(VT_PATH, &f, sizeof f); }
}
static void *vt_create(lv_obj_t *root) {
    Vt *s = (Vt *)app_malloc(sizeof(Vt)); if (!s) return 0;
    fill8(s, 0, sizeof(Vt)); s->idx = 4;
    VtFile f; if (blob_load(VT_PATH, &f, sizeof f) && f.magic == VT_MAGIC && f.idx < VT_NMIN) s->idx = f.idx;
    s->surf = mk_box(root, 0, 0, SCREEN_W, SCREEN_H, 0, C_BLACK); lv_obj_add_event_cb(s->surf, vt_ev, 0, s);
    s->disc = mk_box(s->surf, 0, 0, VT_D, VT_D, 0x7fff, VT_RED); lv_obj_clear_flag(s->disc, FL_CLICKABLE);
    for (u32 i = 0; i < VT_DOTS; i++) {
        s->dot[i] = mk_box(s->surf, VT_CX + VT_DX[i] - VT_DOT / 2, VT_CY + VT_DY[i] - VT_DOT / 2, VT_DOT, VT_DOT, 0x7fff, VT_RED); lv_obj_clear_flag(s->dot[i], FL_CLICKABLE);
    }
    s->l_top = mk_text(s->surf, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    s->l_num = mk_text(s->surf, 0, 142, SCREEN_W, FT_HUGE, C_WHITE, ALIGN_CENTER, "5");
    s->l_unit = mk_text(s->surf, 0, 236, SCREEN_W, FT_BTN, C_WHITE, ALIGN_CENTER, "");
    s->l_hint = mk_text(s->surf, 0, 314, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    s->b_start = mk_pill(root, 1, 344, SCREEN_W - 2, "Start", 0, vt_ev, s);
    vt_set_state(s, ST_SET);
    s->timer = lv_timer_create(vt_tick, 100, s);
    return s;
}
static int vt_back(void *st) { Vt *s = (Vt *)st; if (s->state == ST_SET) return 0; vt_set_state(s, ST_SET); return 1; }
static void vt_destroy(void *st) {
    Vt *s = (Vt *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    awake_set(&s->aw, 0);
    if (s->dirty) { VtFile f; f.magic = VT_MAGIC; f.idx = s->idx; blob_save(VT_PATH, &f, sizeof f); }
    app_free(s);
}
APP_EXPORT(timetimer, "Visual Timer", 0, vt_create, vt_back, vt_destroy)
