/* SPDX-License-Identifier: Apache-2.0 */
/* apps/colorlight/colorlight.c: Color Light, a flashlight like the watch's own, in many colours.
 *
 * The whole screen is one colour and the screen is kept on while the app is open.
 * - Tap anywhere: the next colour (its name shows for 1.5 s).
 * - Hold: a palette of 16 swatches (15 colours and "Rainbow", a slow colour cycle); tap one to pick it. Back or "Close" closes the palette.
 * - Swipe right (back) leaves the app, like every app of the hub.
 * The chosen colour is kept in /user/colorlight.sav, written 3 s after the last change and when the app closes.
 *
 * Brightness is not changed: the only known call writes the user's persistent setting and its signature is not established (knowledge/vibration-display.md).
 * For the brightest light, turn the watch's brightness up first. */
#include "ui.h"

/* knowledge/functions.csv 0x2c224f2c wm_touch_keepalive, void(void): resets the screen-off timer like a touch; nothing to restore (docs/details.md section 4) */
#define wm_touch_keepalive() F(0x2c224f2c, void, (void))()

#define CL_PATH "/user/colorlight.sav"
#define CL_MAGIC 0x4c4f4331u                                      /* "1COL" */
#define CL_N 16                                                   /* 15 colours + rainbow */
#define CL_RAINBOW 15
#define CL_TICK_MS 80
#define CL_NAME_MS 1500

typedef struct { u32 magic; u32 idx; } ClFile;
typedef struct {
    u32 idx, name_t, dirty_t, keep_t;
    u8 dirty, name_on, overlay, longpress;
    u8 hue, pad[3];                                                /* rainbow position 0..191 */
    lv_obj_t *light, *l_name, *l_hint, *ov, *b_close;
    lv_obj_t *ring[CL_N], *sw[CL_N], *l_rgb;
    lv_timer_t *timer;
    char t_name[TXT_MAX];
} Cl;

static const u16 CL_COL[CL_N] = {
    0xffff, 0xfeb5, 0xfde0, 0xffe0, 0xb7e0, 0x07e0, 0x0410, 0x07ff,
    0x96ff, 0x001f, 0x801f, 0xf81f, 0xfb56, 0xf800, 0x8000, 0xffff,
};
static const char *const CL_NAME[CL_N] = {
    "White", "Warm white", "Amber", "Yellow", "Lime", "Green", "Teal", "Cyan",
    "Ice blue", "Blue", "Purple", "Magenta", "Pink", "Red", "Night red", "Rainbow",
};

/* hue 0..191 (six segments of 32) -> RGB565 at full saturation and value; integers only */
static u16 cl_hue(u32 h) {
    u32 f = h & 31u, up = f, dn = 31u - f, r, g, b;
    switch (h >> 5) {
    case 0: r = 31; g = up; b = 0; break;
    case 1: r = dn; g = 31; b = 0; break;
    case 2: r = 0; g = 31; b = up; break;
    case 3: r = 0; g = dn; b = 31; break;
    case 4: r = up; g = 0; b = 31; break;
    default: r = 31; g = 0; b = dn; break;
    }
    return (u16)((r << 11) | ((g * 2u + (g >> 4)) << 5) | b);    /* g: 5 -> 6 bits */
}
/* light colours want dark text */
static u16 cl_ink(u16 c) {
    u32 r = c >> 11, g = (c >> 5) & 63u, b = c & 31u;
    return (r * 2u + g * 2u + b > 100u) ? C_BLACK : C_WHITE;     /* rough luminance, max 31*2 + 63*2 + 31 = 219 */
}
static u16 cl_color(Cl *s) { return s->idx == CL_RAINBOW ? cl_hue(s->hue) : CL_COL[s->idx]; }

static void cl_flush(Cl *s) {
    if (!s->dirty) return;
    s->dirty = 0; ClFile f; f.magic = CL_MAGIC; f.idx = s->idx; blob_save(CL_PATH, &f, sizeof f);
}
static void cl_paint(Cl *s) {
    u16 c = cl_color(s), ink = cl_ink(c);
    set_bg_color(s->light, c);
    set_text_color(s->l_name, ink); set_text_color(s->l_hint, ink);
}
static void cl_show_name(Cl *s) {
    set_txt(s->l_name, s->t_name, CL_NAME[s->idx]);
    lv_obj_clear_flag(s->l_name, FL_HIDDEN);
    s->name_on = 1; s->name_t = lv_tick_get();
}
static void cl_mark(Cl *s) { for (u32 i = 0; i < CL_N; i++) set_bg_color(s->ring[i], i == s->idx ? C_BTN : C_BLACK); }
static void cl_select(Cl *s, u32 idx) {
    s->idx = idx; s->dirty = 1; s->dirty_t = lv_tick_get();
    lv_obj_add_flag(s->l_hint, FL_HIDDEN);
    cl_paint(s); cl_show_name(s); cl_mark(s);
}
static void cl_overlay(Cl *s, int on) {
    s->overlay = (u8)on;
    if (on) { cl_mark(s); lv_obj_clear_flag(s->ov, FL_HIDDEN); } else lv_obj_add_flag(s->ov, FL_HIDDEN);
}

/* the full-screen light: tap = next colour, hold = palette */
static void cl_light_ev(lv_event_t *e) {
    Cl *s = (Cl *)lv_event_get_user_data(e); u32 code = lv_event_get_code(e);
    if (code == EV_PRESSED) { s->longpress = 0; return; }
    if (code == EV_LONG_PRESSED) { if (!s->overlay) { s->longpress = 1; cl_overlay(s, 1); motor_once(1, 1); } return; }
    if (code != EV_CLICKED) return;
    if (s->longpress) { s->longpress = 0; return; }                /* the release that ends a hold is not a tap */
    if (s->overlay) return;
    cl_select(s, (s->idx + 1u) % CL_N); motor_once(1, 1);
}
/* the palette: a swatch picks its colour, Close closes */
static void cl_ov_ev(lv_event_t *e) {
    Cl *s = (Cl *)lv_event_get_user_data(e); lv_obj_t *t = lv_event_get_target(e);
    if (lv_event_get_code(e) != EV_CLICKED) return;
    if (s->longpress) { s->longpress = 0; return; }
    if (t == s->b_close) { cl_overlay(s, 0); motor_once(1, 1); return; }
    for (u32 i = 0; i < CL_N; i++)
        if (t == s->sw[i] || t == s->ring[i] || (i == CL_RAINBOW && t == s->l_rgb)) { cl_select(s, i); cl_overlay(s, 0); motor_once(1, 1); return; }
}

static void cl_tick(lv_timer_t *t) {
    Cl *s = (Cl *)timer_user_data(t); u32 now = lv_tick_get();
    if (now - s->keep_t >= 1000u) { s->keep_t = now; wm_touch_keepalive(); }   /* keep the screen on while the app is open */
    if (s->idx == CL_RAINBOW) { s->hue = (u8)(s->hue >= 190 ? 0 : s->hue + 2); if (!s->overlay) cl_paint(s); }
    if (s->name_on && now - s->name_t > CL_NAME_MS) { s->name_on = 0; lv_obj_add_flag(s->l_name, FL_HIDDEN); }
    if (s->dirty && now - s->dirty_t > 3000u) cl_flush(s);
}

static void *cl_create(lv_obj_t *root) {
    Cl *s = (Cl *)app_malloc(sizeof(Cl)); if (!s) return 0;
    fill8(s, 0, sizeof(Cl));
    ClFile f; if (blob_load(CL_PATH, &f, sizeof f) && f.magic == CL_MAGIC && f.idx < CL_N) s->idx = f.idx;

    s->light = mk_box(root, 0, 0, SCREEN_W, SCREEN_H, 0, CL_COL[0]);
    lv_obj_add_event_cb(s->light, cl_light_ev, 0, s);
    s->l_name = mk_text(s->light, 0, 170, SCREEN_W, FT_NAME, C_BLACK, ALIGN_CENTER, "");
    s->l_hint = mk_text(s->light, 0, 360, SCREEN_W, FT_SMALL, C_BLACK, ALIGN_CENTER, "Tap: next  Hold: colours");

    s->ov = mk_box(root, 0, 0, SCREEN_W, SCREEN_H, 0, C_BLACK);
    mk_text(s->ov, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "Colours");
    for (u32 i = 0; i < CL_N; i++) {
        i32 x = 6 + (i32)(i & 3u) * 62, y = 42 + (i32)(i >> 2) * 74;
        s->ring[i] = mk_box(s->ov, x, y, 60, 60, 100, C_BLACK); lv_obj_add_event_cb(s->ring[i], cl_ov_ev, 0, s);
        s->sw[i] = mk_box(s->ring[i], 5, 5, 50, 50, 100, i == CL_RAINBOW ? C_CARD : CL_COL[i]); lv_obj_add_event_cb(s->sw[i], cl_ov_ev, 0, s);
    }
    s->l_rgb = mk_text(s->sw[CL_RAINBOW], 0, 13, 50, FT_SMALL, C_WHITE, ALIGN_CENTER, "RGB");
    s->b_close = mk_pill(s->ov, 6, 344, 244, "Close", 0, cl_ov_ev, s);
    lv_obj_add_flag(s->ov, FL_HIDDEN);

    cl_paint(s); cl_show_name(s);
    s->keep_t = lv_tick_get(); wm_touch_keepalive();
    s->timer = lv_timer_create(cl_tick, CL_TICK_MS, s);
    return s;
}
static int cl_back(void *st) { Cl *s = (Cl *)st; if (s->overlay) { cl_overlay(s, 0); return 1; } return 0; }
static void cl_destroy(void *st) {                                 /* widgets are already deleted: no LVGL calls here */
    Cl *s = (Cl *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    cl_flush(s); app_free(s);
}
APP_EXPORT(colorlight, "Color Light", 0, cl_create, cl_back, cl_destroy)
