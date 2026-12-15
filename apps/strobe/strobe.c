/* SPDX-License-Identifier: Apache-2.0 */
/* apps/strobe/strobe.c: Strobe, a flashing full-screen light.
 *
 * - Tap: start / stop. Drag up / down: speed, 1..10 flashes a second (capped at 10 on purpose: flashing around 15-25 Hz is the range most likely to trigger photosensitive seizures).
 * - Hold: next colour (White, Red, Blue, Green, Police = red and blue in turn).
 * - Each flash is a quarter of the period (at least 30 ms), the rest is black. The phase comes from lv_tick_get differences, not from counting timer calls.
 * - Full brightness through the stock Flashlight's helper while the app is open; destroy puts the user's brightness back (flashlight_brightness_restore), as Color Light does.
 * - The screen is kept on (wm_touch_keepalive) only while it flashes; stopped, the watch sleeps as usual.
 * Speed and colour are kept in /user/strobe.sav. */
#include "ui.h"

#define wm_touch_keepalive() F(0x2c224f2c, void, (void))()        /* knowledge/functions.csv; used by Color Light on the watch */
#define fl_bri_apply(v) F(0x2c1f0454, u32, (u32))(v)              /* knowledge/functions.csv: HW (Color Light) */
#define fl_bri_restore() F(0x2c1f0446, void, (void))()
#define lv_indev_get_point(i, p) F(0x2c279310, void, (lv_indev_t *, i32 *))(i, p)

#define EV_PRESSING 2
#define SB_PATH "/user/strobe.sav"
#define SB_MAGIC 0x31425453u                                      /* "STB1" */
#define SB_HZ_MAX 10
#define SB_NCOL 5
#define SB_POLICE 4
#define SB_STEP_PX 28
#define SB_MOVE_PX 12

typedef struct { u32 magic, hz, col; } SbFile;
typedef struct {
    u32 hz, col, t0, keep_t, info_t, dirty_t, flashes;
    i32 y0, ystart;
    u8 running, lit, longpress, dragged, info_on, dirty, pad[2];
    lv_obj_t *light, *l_title, *l_info, *l_hint, *l_warn;
    lv_timer_t *timer;
    char t_info[TXT_MAX];
} Sb;

static const u16 SB_COL[SB_NCOL] = { 0xffff, 0xf800, 0x001f, 0x07e0, 0xf800 };
static const char *const SB_NAME[SB_NCOL] = { "White", "Red", "Blue", "Green", "Police" };

static void sb_flush(Sb *s) { if (!s->dirty) return; s->dirty = 0; SbFile f; f.magic = SB_MAGIC; f.hz = s->hz; f.col = s->col; blob_save(SB_PATH, &f, sizeof f); }
static void sb_changed(Sb *s) { s->dirty = 1; s->dirty_t = lv_tick_get(); }
static void sb_texts(Sb *s, int show) {
    u32 f = show ? 0 : FL_HIDDEN;
    if (f) { lv_obj_add_flag(s->l_title, FL_HIDDEN); lv_obj_add_flag(s->l_hint, FL_HIDDEN); lv_obj_add_flag(s->l_warn, FL_HIDDEN); }
    else { lv_obj_clear_flag(s->l_title, FL_HIDDEN); lv_obj_clear_flag(s->l_hint, FL_HIDDEN); lv_obj_clear_flag(s->l_warn, FL_HIDDEN); }
}
static void sb_info(Sb *s) {
    char b[TXT_MAX], *e = putn(b, s->hz, 1); e = put(e, " Hz  "); put(e, SB_NAME[s->col]);
    set_txt(s->l_info, s->t_info, b); lv_obj_clear_flag(s->l_info, FL_HIDDEN);
    s->info_on = 1; s->info_t = lv_tick_get();
}
static void sb_set_lit(Sb *s, int lit) {
    if (lit == s->lit) return;
    s->lit = (u8)lit;
    if (lit) { s->flashes++; set_bg_color(s->light, s->col == SB_POLICE ? ((s->flashes & 1) ? 0xf800 : 0x001f) : SB_COL[s->col]); }
    else set_bg_color(s->light, C_BLACK);
    set_text_color(s->l_info, (lit && s->col != SB_POLICE && s->col != 2) ? C_BLACK : C_WHITE);
}
static void sb_start(Sb *s, int on) {
    s->running = (u8)on; s->t0 = lv_tick_get(); s->flashes = 0;
    sb_texts(s, !on); sb_set_lit(s, 0);
    if (on) { s->keep_t = s->t0; wm_touch_keepalive(); }
}
static i32 sb_touch_y(void) { i32 p[2]; p[0] = p[1] = 0; lv_indev_get_point(lv_indev_get_act(), p); return p[1]; }

static void sb_ev(lv_event_t *e) {
    Sb *s = (Sb *)lv_event_get_user_data(e); u32 code = lv_event_get_code(e);
    if (code == EV_PRESSED) { s->longpress = 0; s->dragged = 0; s->y0 = s->ystart = sb_touch_y(); return; }
    if (code == EV_PRESSING) {
        i32 y = sb_touch_y(), d = y - s->ystart;
        if (d > SB_MOVE_PX || d < -SB_MOVE_PX) s->dragged = 1;
        while (y <= s->y0 - SB_STEP_PX) { s->y0 -= SB_STEP_PX; if (s->hz < SB_HZ_MAX) { s->hz++; s->t0 = lv_tick_get(); sb_changed(s); } sb_info(s); }
        while (y >= s->y0 + SB_STEP_PX) { s->y0 += SB_STEP_PX; if (s->hz > 1) { s->hz--; s->t0 = lv_tick_get(); sb_changed(s); } sb_info(s); }
        return;
    }
    if (code == EV_LONG_PRESSED) { if (!s->dragged) { s->longpress = 1; s->col = (s->col + 1u) % SB_NCOL; sb_changed(s); sb_info(s); motor_once(1, 1); } return; }
    if (code != EV_CLICKED) return;
    if (s->longpress || s->dragged) { s->longpress = 0; s->dragged = 0; return; }
    sb_start(s, !s->running); sb_info(s); motor_once(1, 1);
}
static void sb_tick(lv_timer_t *t) {
    Sb *s = (Sb *)timer_user_data(t); u32 now = lv_tick_get();
    if (s->running) {
        u32 period = 1000u / s->hz, on = period / 4u; if (on < 30u) on = 30u;
        sb_set_lit(s, (now - s->t0) % period < on);
        if (now - s->keep_t >= 1000u) { s->keep_t = now; wm_touch_keepalive(); }   /* only while flashing */
    }
    if (s->info_on && now - s->info_t > 1500u) { s->info_on = 0; if (s->running) lv_obj_add_flag(s->l_info, FL_HIDDEN); }
    if (s->dirty && now - s->dirty_t > 3000u) sb_flush(s);
}
static void *sb_create(lv_obj_t *root) {
    Sb *s = (Sb *)app_malloc(sizeof(Sb)); if (!s) return 0;
    fill8(s, 0, sizeof(Sb)); s->hz = 5;
    SbFile f; if (blob_load(SB_PATH, &f, sizeof f) && f.magic == SB_MAGIC && f.hz >= 1 && f.hz <= SB_HZ_MAX && f.col < SB_NCOL) { s->hz = f.hz; s->col = f.col; }
    s->light = mk_box(root, 0, 0, SCREEN_W, SCREEN_H, 0, C_BLACK);
    lv_obj_add_event_cb(s->light, sb_ev, 0, s);
    s->l_title = mk_text(s->light, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "Strobe");
    s->l_info = mk_text(s->light, 0, 170, SCREEN_W, FT_NAME, C_WHITE, ALIGN_CENTER, "");
    s->l_hint = mk_text(s->light, 8, 250, SCREEN_W - 16, FT_SMALL, C_MUTED, ALIGN_CENTER, "Tap: start / stop\nDrag: speed  Hold: colour");
    s->l_warn = mk_text(s->light, 8, 330, SCREEN_W - 16, FT_SMALL, C_WARN, ALIGN_CENTER, "Flashing light: not for\nphotosensitive people");
    sb_info(s); s->info_on = 0;                                   /* stays while stopped */
    fl_bri_apply(255);
    s->timer = lv_timer_create(sb_tick, 10, s);
    return s;
}
static int sb_back(void *st) { (void)st; return 0; }
static void sb_destroy(void *st) {
    Sb *s = (Sb *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    fl_bri_restore();
    sb_flush(s); app_free(s);
}
APP_EXPORT(strobe, "Strobe", 0, sb_create, sb_back, sb_destroy)
