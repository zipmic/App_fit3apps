/* SPDX-License-Identifier: Apache-2.0 */
/* apps/colorlight/colorlight.c: Color Light, a flashlight like the watch's own, in many colours.
 *
 * The whole screen is one colour and the screen stays on while the app is open, up to 10 minutes after the last touch (then the watch may sleep as usual; a touch turns it
 * back on). The screen-off check is switched off with wm_set_screen_off_disabled and the value found on opening is put back on closing (knowledge/vibration-display.md):
 * wm_touch_keepalive alone is not enough on the watch, it is ignored after some kinds of wake.
 * - Tap anywhere: the next colour (its name shows for 1.5 s).
 * - Drag up / down: brightness, 10 steps like the stock Flashlight (a vertical bar, filled from the bottom, shows the level).
 * - Hold: a palette of 16 swatches (15 colours and "Rainbow", a slow colour cycle); tap one to pick it. Back or "Close" closes the palette.
 * - Swipe right (back) leaves the app, like every app of the hub.
 * The colour and the brightness are kept in /user/colorlight.sav, written 3 s after the last change and when the app closes.
 *
 * Brightness (knowledge/vibration-display.md, "Adaptive brightness overrides an app's level"): the GUI task's window-manager tick runs a brightness glide (0x2c1427d8) on every
 * loop that moves the display towards the saved brightness setting (or the light sensor's level while adaptive brightness runs); only the stock Flashlight's window is skipped.
 * Setting the display alone therefore drifts back (watch report 2026-12-17). So while the app is open our level is the saved setting (kv_display_brightness_set, which also sets
 * the display), and destroy puts the value found on opening back. A watch reset while the app is open would leave our level as the setting.
 * Adaptive brightness: as the stock Flashlight does while it is shown, remember whether its sensor timer ran, stop it on opening and start it again on closing; if the firmware
 * starts it again while we are open (a wake), the timer stops it again. */
#include "ui.h"

/* knowledge/functions.csv 0x2c224d60 / 0x2c224d6c: wm+0xe7, non-zero = the window manager never turns the screen off by timeout. Always put the old value back in destroy. */
#define wm_set_screen_off_disabled(v) F(0x2c224d60, void, (u32))(v)
#define wm_get_screen_off_disabled() F(0x2c224d6c, u32, (void))()
/* knowledge/functions.csv 0x2c1f0454 / 0x2c1f0446: the stock Flashlight's brightness helpers (own disassembly, tier DISASM) */
#define kv_display_brightness_get() F(0x2c0e4570, u32, (void))()   /* knowledge/functions.csv: KV 0x110 field +8 */
#define kv_display_brightness_set(v) F(0x2c0e44c4, void, (u32))(v) /* writes KV 0x110 +8, then the display; destroy puts the old value back */
/* knowledge/functions.csv 0x2c0e4150 / 0x2c14de74 / 0x2c14deac / 0x2c14df80: the adaptive-brightness setting and its sensor timer, as the stock Flashlight uses them (DISASM) */
#define kv_adaptive_brightness_get() F(0x2c0e4150, u32, (void))()
#define adaptive_brightness_running() F(0x2c14de74, u32, (void))()
#define adaptive_brightness_stop() F(0x2c14deac, u32, (void))()
#define adaptive_brightness_start() F(0x2c14df80, u32, (void))()
/* knowledge/functions.csv 0x2c279310 lv_indev_get_point(indev, lv_point_t *): two 32-bit coordinates */
#define lv_indev_get_point(i, p) F(0x2c279310, void, (lv_indev_t *, i32 *))(i, p)

#define EV_PRESSING 2
#define CL_PATH "/user/colorlight.sav"
#define CL_MAGIC 0x4c4f4332u                                      /* "2COL": colour + brightness */
#define CL_N 16                                                   /* 15 colours + rainbow */
#define CL_RAINBOW 15
#define CL_TICK_MS 80
#define CL_NAME_MS 1500
#define CL_BRI_MAX 10
#define CL_STEP_PX 28                                             /* drag distance per brightness step: the 10 steps take 252 px */
#define CL_MOVE_PX 12                                             /* a press that moved more than this is a drag, not a tap */
#define CL_AWAKE_MS (10u * 60u * 1000u)                              /* the screen stays on this long after the last touch */
#define CL_BAR_W 64                                               /* the vertical brightness bar: a pill like the stock Flashlight's slider */
#define CL_BAR_H 240
#define CL_BAR_Y 92
#define CL_NAME_Y 170                                             /* the colour name in the middle; "Brightness" goes above the bar */
#define CL_BRI_Y 40

typedef struct { u32 magic; u32 idx; u32 bri; } ClFile;
typedef struct {
    u32 idx, bri, name_t, dirty_t, touch_t, so_prev;              /* so_prev: the screen-off flag found on opening */
    u32 kv_orig, kv_now;                                           /* the saved brightness found on opening; the value we set */
    i32 y0, ystart;                                                /* drag anchor and start */
    u8 dirty, name_on, overlay, longpress;
    u8 dragged, hue, awake, als;                                   /* als: adaptive brightness was running on opening (start it again on closing) */                                   /* awake: screen-off is disabled by us now */                                       /* hue: rainbow position 0..191 */
    lv_obj_t *light, *l_name, *l_hint, *bar, *bar_fill, *ov, *b_close;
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
    s->dirty = 0; ClFile f; f.magic = CL_MAGIC; f.idx = s->idx; f.bri = s->bri; blob_save(CL_PATH, &f, sizeof f);
}
static void cl_changed(Cl *s) { s->dirty = 1; s->dirty_t = lv_tick_get(); }
static void cl_paint(Cl *s) {
    u16 c = cl_color(s), ink = cl_ink(c);
    set_bg_color(s->light, c);
    set_text_color(s->l_name, ink); set_text_color(s->l_hint, ink); set_bg_color(s->bar_fill, ink);
}
static void cl_show(Cl *s, const char *text, int bar) {
    set_txt(s->l_name, s->t_name, text);
    lv_obj_set_pos(s->l_name, 0, bar ? CL_BRI_Y : CL_NAME_Y);
    lv_obj_clear_flag(s->l_name, FL_HIDDEN);
    if (bar) lv_obj_clear_flag(s->bar, FL_HIDDEN); else lv_obj_add_flag(s->bar, FL_HIDDEN);
    s->name_on = 1; s->name_t = lv_tick_get();
}
static void cl_mark(Cl *s) { for (u32 i = 0; i < CL_N; i++) set_bg_color(s->ring[i], i == s->idx ? C_BTN : C_BLACK); }
static void cl_select(Cl *s, u32 idx) {
    s->idx = idx; cl_changed(s);
    lv_obj_add_flag(s->l_hint, FL_HIDDEN);
    cl_paint(s); cl_show(s, CL_NAME[s->idx], 0); cl_mark(s);
}
/* level 1..10 -> the value the stock helper maps back to that level (30, 55, .., 255) */
static void cl_bri_apply(Cl *s) {                                 /* the stock Flashlight's 10 levels: 30 + 25 * (n - 1) */
    u32 v = 30u + 25u * (s->bri - 1u);
    if (v != s->kv_now) { s->kv_now = v; kv_display_brightness_set(v); }
}
static void cl_bar_fill(Cl *s) {                                   /* filled from the bottom */
    i32 h = (i32)(CL_BAR_H * s->bri / CL_BRI_MAX);
    lv_obj_set_size(s->bar_fill, CL_BAR_W, h); lv_obj_set_pos(s->bar_fill, 0, CL_BAR_H - h);
}
static void cl_bri_step(Cl *s, int up) {
    if (up ? s->bri >= CL_BRI_MAX : s->bri <= 1) return;
    s->bri = up ? s->bri + 1 : s->bri - 1; cl_changed(s);
    cl_bri_apply(s);
    cl_bar_fill(s);
    lv_obj_add_flag(s->l_hint, FL_HIDDEN);
    cl_show(s, "Brightness", 1);
}
static void cl_overlay(Cl *s, int on) {
    s->overlay = (u8)on;
    if (on) { cl_mark(s); lv_obj_clear_flag(s->ov, FL_HIDDEN); } else lv_obj_add_flag(s->ov, FL_HIDDEN);
}
static void cl_awake(Cl *s, int on) {
    if (on) { s->touch_t = lv_tick_get(); if (!s->awake) { s->awake = 1; wm_set_screen_off_disabled(1); } }
    else if (s->awake) { s->awake = 0; wm_set_screen_off_disabled(s->so_prev); }
}
static i32 cl_touch_y(void) { i32 p[2]; p[0] = p[1] = 0; lv_indev_get_point(lv_indev_get_act(), p); return p[1]; }

/* the full-screen light: tap = next colour, drag up/down = brightness, hold = palette */
static void cl_light_ev(lv_event_t *e) {
    Cl *s = (Cl *)lv_event_get_user_data(e); u32 code = lv_event_get_code(e);
    if (code == EV_PRESSED) { cl_awake(s, 1); s->longpress = 0; s->dragged = 0; s->y0 = s->ystart = cl_touch_y(); return; }
    if (code == EV_PRESSING) {
        if (s->overlay) return;
        i32 y = cl_touch_y(), d = y - s->ystart;
        if (d > CL_MOVE_PX || d < -CL_MOVE_PX) s->dragged = 1;
        while (y <= s->y0 - CL_STEP_PX) { s->y0 -= CL_STEP_PX; cl_bri_step(s, 1); }      /* finger up: brighter */
        while (y >= s->y0 + CL_STEP_PX) { s->y0 += CL_STEP_PX; cl_bri_step(s, 0); }
        return;
    }
    if (code == EV_LONG_PRESSED) { if (!s->overlay && !s->dragged) { s->longpress = 1; cl_overlay(s, 1); motor_once(1, 1); } return; }
    if (code != EV_CLICKED) return;
    if (s->longpress || s->dragged) { s->longpress = 0; s->dragged = 0; return; }   /* the release that ends a hold or a drag is not a tap */
    if (s->overlay) return;
    cl_select(s, (s->idx + 1u) % CL_N); motor_once(1, 1);
}
/* the palette: a swatch picks its colour, Close closes */
static void cl_ov_ev(lv_event_t *e) {
    Cl *s = (Cl *)lv_event_get_user_data(e); lv_obj_t *t = lv_event_get_target(e);
    if (lv_event_get_code(e) != EV_CLICKED) return;
    cl_awake(s, 1);
    if (s->longpress) { s->longpress = 0; return; }
    if (t == s->b_close) { cl_overlay(s, 0); motor_once(1, 1); return; }
    for (u32 i = 0; i < CL_N; i++)
        if (t == s->sw[i] || t == s->ring[i] || (i == CL_RAINBOW && t == s->l_rgb)) { cl_select(s, i); cl_overlay(s, 0); motor_once(1, 1); return; }
}

static void cl_tick(lv_timer_t *t) {
    Cl *s = (Cl *)timer_user_data(t); u32 now = lv_tick_get();
    if (s->als && adaptive_brightness_running()) { adaptive_brightness_stop(); s->kv_now = 0; cl_bri_apply(s); }   /* restarted behind our back (a wake): ours again */
    if (s->awake && now - s->touch_t > CL_AWAKE_MS) cl_awake(s, 0);   /* 10 min untouched: let the watch sleep (battery); the next touch turns it back on */
    if (s->idx == CL_RAINBOW) { s->hue = (u8)(s->hue >= 190 ? 0 : s->hue + 2); if (!s->overlay) cl_paint(s); }
    if (s->name_on && now - s->name_t > CL_NAME_MS) { s->name_on = 0; lv_obj_add_flag(s->l_name, FL_HIDDEN); lv_obj_add_flag(s->bar, FL_HIDDEN); }
    if (s->dirty && now - s->dirty_t > 3000u) cl_flush(s);
}

static void *cl_create(lv_obj_t *root) {
    Cl *s = (Cl *)app_malloc(sizeof(Cl)); if (!s) return 0;
    fill8(s, 0, sizeof(Cl)); s->bri = CL_BRI_MAX;
    ClFile f;
    if (blob_load(CL_PATH, &f, sizeof f) && f.magic == CL_MAGIC && f.idx < CL_N && f.bri >= 1 && f.bri <= CL_BRI_MAX) { s->idx = f.idx; s->bri = f.bri; }

    s->light = mk_box(root, 0, 0, SCREEN_W, SCREEN_H, 0, CL_COL[0]);
    lv_obj_add_event_cb(s->light, cl_light_ev, 0, s);
    s->l_name = mk_text(s->light, 0, CL_NAME_Y, SCREEN_W, FT_NAME, C_BLACK, ALIGN_CENTER, "");
    s->bar = mk_box(s->light, (SCREEN_W - CL_BAR_W) / 2, CL_BAR_Y, CL_BAR_W, CL_BAR_H, CL_BAR_W / 2, 0x8410); lv_obj_clear_flag(s->bar, FL_CLICKABLE);
    s->bar_fill = mk_box(s->bar, 0, 0, CL_BAR_W, CL_BAR_H, CL_BAR_W / 2, C_BLACK); lv_obj_clear_flag(s->bar_fill, FL_CLICKABLE);
    cl_bar_fill(s);
    lv_obj_add_flag(s->bar, FL_HIDDEN);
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

    cl_paint(s); cl_show(s, CL_NAME[s->idx], 0);
    s->kv_orig = kv_display_brightness_get();                     /* before the adaptive stop, which may write the setting */
    if (kv_adaptive_brightness_get()) { s->als = (u8)(adaptive_brightness_running() != 0); adaptive_brightness_stop(); }   /* as the stock Flashlight on showing */
    cl_bri_apply(s);
    s->so_prev = wm_get_screen_off_disabled(); cl_awake(s, 1);
    s->timer = lv_timer_create(cl_tick, CL_TICK_MS, s);
    return s;
}
static int cl_back(void *st) { Cl *s = (Cl *)st; if (s->overlay) { cl_overlay(s, 0); return 1; } return 0; }
static void cl_destroy(void *st) {                                 /* widgets are already deleted: no LVGL calls here */
    Cl *s = (Cl *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    wm_set_screen_off_disabled(s->so_prev);                        /* the screen-off behaviour as we found it */
    kv_display_brightness_set(s->kv_orig);                         /* the user's saved brightness as found */
    if (s->als && kv_adaptive_brightness_get()) adaptive_brightness_start();   /* and adaptive brightness back on, as it does on hiding */
    cl_flush(s); app_free(s);
}
APP_EXPORT(colorlight, "Color Light", 0, cl_create, cl_back, cl_destroy)
