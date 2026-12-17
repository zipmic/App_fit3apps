/* SPDX-License-Identifier: Apache-2.0 */
/* apps/nightlight/nightlight.c: Night Light, a dim full-screen light for a child's bedtime that fades out by itself.
 *
 * - Tap: next colour (Amber, Red, Warm, Pink, Purple, Blue, Green). Drag up / down: brightness, 10 steps (starts at 2 of 10). Hold: the timer, 5 / 10 / 20 / 30 / 60 minutes.
 * - The light stays for the first half of the timer, then fades to black over the second half (the colour is scaled, no floats). At the end the screen is black, the brightness
 *   setting is given back and the screen-off check too, so the watch goes to sleep. A tap then starts it again.
 * - Every change starts the timer again. The name of the setting shows for 2 s; otherwise the screen is only light.
 * - Brightness is held as the saved setting while it shines and given back at the end and on closing (apps/_lib/applib.h). Colour, brightness and timer: /user/nightlight.sav. */
#include "ui.h"
#include "../_lib/applib.h"

#define NL_PATH "/user/nightlight.sav"
#define NL_MAGIC 0x314c474eu                                      /* "NGL1" */
#define NL_NCOL 7
#define NL_NTMR 5
#define NL_STEP_PX 28
#define NL_MOVE_PX 12
#define NL_INFO_MS 2000u

typedef struct { u32 magic, col, bri, tmr; } NlFile;
typedef struct {
    u32 col, bri, tmr, t0, info_t, dirty_t, k, rng;
    i32 y0, ystart;
    u8 lit, info_on, dirty, longpress, dragged, pad[3];
    Awake aw; Bri br;
    lv_obj_t *light, *l_info, *l_hint;
    lv_timer_t *timer;
    char t_info[TXT_MAX];
} Nl;

static const u16 NL_COL[NL_NCOL] = { 0xfd00, 0xf800, 0xfe4f, 0xfb56, 0x91ff, 0x2a9f, 0x064a };
static const char *const NL_NAME[NL_NCOL] = { "Amber", "Red", "Warm", "Pink", "Purple", "Blue", "Green" };
static const u8 NL_MIN[NL_NTMR] = { 5, 10, 20, 30, 60 };

static void nl_flush(Nl *s) { if (!s->dirty) return; s->dirty = 0; NlFile f; f.magic = NL_MAGIC; f.col = s->col; f.bri = s->bri; f.tmr = s->tmr; blob_save(NL_PATH, &f, sizeof f); }
static void nl_info(Nl *s, const char *t) { set_txt(s->l_info, s->t_info, t); lv_obj_clear_flag(s->l_info, FL_HIDDEN); s->info_on = 1; s->info_t = lv_tick_get(); }
static void nl_paint(Nl *s, u32 k) { s->k = k; set_bg_color(s->light, rgb_scale(NL_COL[s->col], k)); }
static void nl_start(Nl *s) {                                       /* (re)start the light and its timer */
    s->lit = 1; s->t0 = lv_tick_get(); awake_set(&s->aw, 1); bri_hold(&s->br, bri_level(s->bri)); nl_paint(s, 256);
}
static void nl_changed(Nl *s) { s->dirty = 1; s->dirty_t = lv_tick_get(); nl_start(s); }
static void nl_tmr_text(Nl *s) { char b[TXT_MAX], *e = put(b, "Off in "); e = putn(e, NL_MIN[s->tmr], 1); put(e, " min"); nl_info(s, b); }
static void nl_bri_text(Nl *s) { char b[TXT_MAX], *e = put(b, "Brightness "); putn(e, s->bri, 1); nl_info(s, b); }

static void nl_ev(lv_event_t *e) {
    Nl *s = (Nl *)lv_event_get_user_data(e); u32 code = lv_event_get_code(e); i32 x, y;
    if (code == EV_PRESSED) { s->longpress = 0; s->dragged = 0; touch_xy(&x, &y); s->y0 = s->ystart = y; return; }
    if (code == EV_PRESSING) {
        if (!s->lit) return;
        touch_xy(&x, &y); i32 d = y - s->ystart;
        if (d > NL_MOVE_PX || d < -NL_MOVE_PX) s->dragged = 1;
        while (y <= s->y0 - NL_STEP_PX) { s->y0 -= NL_STEP_PX; if (s->bri < 10) { s->bri++; nl_changed(s); } nl_bri_text(s); }
        while (y >= s->y0 + NL_STEP_PX) { s->y0 += NL_STEP_PX; if (s->bri > 1) { s->bri--; nl_changed(s); } nl_bri_text(s); }
        return;
    }
    if (code == EV_LONG_PRESSED) {
        if (s->dragged || !s->lit) return;
        s->longpress = 1; s->tmr = (s->tmr + 1u) % NL_NTMR; nl_changed(s); nl_tmr_text(s); motor_once(1, 1); return;
    }
    if (code != EV_CLICKED) return;
    if (s->longpress || s->dragged) { s->longpress = s->dragged = 0; return; }
    lv_obj_add_flag(s->l_hint, FL_HIDDEN);
    if (!s->lit) { nl_start(s); nl_info(s, NL_NAME[s->col]); return; }   /* faded out: a tap lights it again, same colour */
    s->col = (s->col + 1u) % NL_NCOL; nl_changed(s); nl_info(s, NL_NAME[s->col]);
}
static void nl_tick(lv_timer_t *t) {
    Nl *s = (Nl *)timer_user_data(t); u32 now = lv_tick_get();
    bri_tick(&s->br);
    if (s->lit) {
        u32 total = NL_MIN[s->tmr] * 60000u, half = total / 2u, el = now - s->t0, k = 256;
        if (el >= total) {                                          /* the end: black, the user's brightness back, the watch may sleep */
            s->lit = 0; nl_paint(s, 0); lv_obj_add_flag(s->l_info, FL_HIDDEN); lv_obj_add_flag(s->l_hint, FL_HIDDEN); s->info_on = 0;
            bri_release(&s->br); awake_set(&s->aw, 0);
        } else {
            if (el > half) k = (u32)(((total - el) / 100u) * 256u / (half / 100u));
            if (k != s->k && (k == 256 || s->k > k + 1 || k < 8)) nl_paint(s, k);   /* repaint only in steps of 2/256 */
        }
    }
    if (s->info_on && now - s->info_t > NL_INFO_MS) { s->info_on = 0; lv_obj_add_flag(s->l_info, FL_HIDDEN); }
    if (s->dirty && now - s->dirty_t > 3000u) nl_flush(s);
}
static void *nl_create(lv_obj_t *root) {
    Nl *s = (Nl *)app_malloc(sizeof(Nl)); if (!s) return 0;
    fill8(s, 0, sizeof(Nl)); s->bri = 2; s->tmr = 2;
    NlFile f; if (blob_load(NL_PATH, &f, sizeof f) && f.magic == NL_MAGIC && f.col < NL_NCOL && f.bri >= 1 && f.bri <= 10 && f.tmr < NL_NTMR) { s->col = f.col; s->bri = f.bri; s->tmr = f.tmr; }
    s->light = mk_box(root, 0, 0, SCREEN_W, SCREEN_H, 0, NL_COL[s->col]);
    lv_obj_add_event_cb(s->light, nl_ev, 0, s);
    s->l_info = mk_text(s->light, 0, 170, SCREEN_W, FT_NAME, C_BLACK, ALIGN_CENTER, "");
    s->l_hint = mk_text(s->light, 8, 300, SCREEN_W - 16, FT_SMALL, C_BLACK, ALIGN_CENTER, "Tap: colour  Hold: timer\nDrag: brightness");
    nl_start(s); nl_tmr_text(s); s->info_t += 1000u;                /* the timer shows 3 s on opening */
    s->timer = lv_timer_create(nl_tick, 100, s);
    return s;
}
static int nl_back(void *st) { (void)st; return 0; }
static void nl_destroy(void *st) {
    Nl *s = (Nl *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    awake_set(&s->aw, 0); bri_release(&s->br);
    nl_flush(s); app_free(s);
}
APP_EXPORT(nightlight, "Night Light", 0, nl_create, nl_back, nl_destroy)
