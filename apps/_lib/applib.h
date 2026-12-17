/* SPDX-License-Identifier: Apache-2.0 */
/* apps/_lib/applib.h: helpers shared by the apps in apps/ (include it after ui.h). Everything here is a macro or an unused-safe static function: no globals.
 *
 * - Awake: keep the screen on (the window manager's screen-off check off) while the app needs it, and give the value found on opening back. knowledge/vibration-display.md.
 * - Bri: hold a brightness while the app is open. The GUI task's brightness glide moves the display towards the saved setting (or the light sensor's level), so the level is
 *   held as the saved setting and the value found is put back on release; adaptive brightness is stopped as the stock Flashlight does and started again on release.
 *   [HW: Color Light, 2026-12-17]. A watch reset while an app holds it leaves the app's level as the setting.
 * - rng_*: xorshift32 stirred with the tick (no hardware generator is known).
 * - rgb_scale: an RGB565 colour times k/256 (fades without floats).
 * - touch_xy: where the finger is now. */
#ifndef F3_APPLIB_H
#define F3_APPLIB_H

#define wm_set_screen_off_disabled(v) F(0x2c224d60, void, (u32))(v)   /* knowledge/functions.csv: wm+0xe7; always put the old value back */
#define wm_get_screen_off_disabled() F(0x2c224d6c, u32, (void))()
#define kv_display_brightness_get() F(0x2c0e4570, u32, (void))()      /* KV 0x110 field +8 */
#define kv_display_brightness_set(v) F(0x2c0e44c4, void, (u32))(v)    /* writes KV 0x110 +8, then the display */
#define kv_adaptive_brightness_get() F(0x2c0e4150, u32, (void))()
#define adaptive_brightness_running() F(0x2c14de74, u32, (void))()
#define adaptive_brightness_stop() F(0x2c14deac, u32, (void))()
#define adaptive_brightness_start() F(0x2c14df80, u32, (void))()
#define lv_indev_get_point(i, p) F(0x2c279310, void, (lv_indev_t *, i32 *))(i, p)

#define EV_PRESSING 2
#define EV_RELEASED 8
#define FL_GESTURE_BUBBLE (1u << 15)
#define DIR_LEFT 1
#define DIR_RIGHT 2
#define DIR_UP 4
#define DIR_DOWN 8

typedef struct { u32 so_prev; u8 on, init, pad[2]; } Awake;
H void awake_set(Awake *a, int on) {
    if (!a->init) { a->init = 1; a->so_prev = wm_get_screen_off_disabled(); }
    if (on && !a->on) { a->on = 1; wm_set_screen_off_disabled(1); }
    else if (!on && a->on) { a->on = 0; wm_set_screen_off_disabled(a->so_prev); }
}

typedef struct { u32 orig, now; u8 held, als, pad[2]; } Bri;
H u32 bri_level(u32 n) { return 30u + 25u * (n - 1u); }               /* the stock Flashlight's 10 levels, n = 1..10 */
H void bri_hold(Bri *b, u32 v) {
    if (!b->held) {
        b->held = 1; b->now = 0; b->orig = kv_display_brightness_get(); b->als = 0;   /* the setting first: the adaptive stop may write it */
        if (kv_adaptive_brightness_get()) { b->als = (u8)(adaptive_brightness_running() != 0); adaptive_brightness_stop(); }
    }
    if (v != b->now) { b->now = v; kv_display_brightness_set(v); }
}
H void bri_tick(Bri *b) {                                              /* call from the app's timer: a wake may start the sensor again */
    if (b->held && b->als && adaptive_brightness_running()) { u32 v = b->now; adaptive_brightness_stop(); b->now = 0; bri_hold(b, v); }
}
H void bri_release(Bri *b) {
    if (!b->held) return;
    b->held = 0; kv_display_brightness_set(b->orig);
    if (b->als && kv_adaptive_brightness_get()) adaptive_brightness_start();
}

H u32 rng_next(u32 *r) { u32 x = *r ^ lv_tick_get(); x ^= x << 13; x ^= x >> 17; x ^= x << 5; *r = x ? x : 0x9e3779b9u; return *r; }
H u32 rng_below(u32 *r, u32 n) { return rng_next(r) % n; }

H u16 rgb_scale(u16 c, u32 k) {
    u32 r = (c >> 11) & 31u, g = (c >> 5) & 63u, b = c & 31u;
    if (k > 256u) k = 256u;
    return (u16)(((r * k >> 8) << 11) | ((g * k >> 8) << 5) | (b * k >> 8));
}
H void touch_xy(i32 *x, i32 *y) { i32 p[2]; p[0] = p[1] = 0; lv_indev_get_point(lv_indev_get_act(), p); *x = p[0]; *y = p[1]; }
H u32 isqrt(u32 v) { u32 r = 0, b = 1u << 30; while (b > v) b >>= 2; while (b) { if (v >= r + b) { v -= r + b; r = (r >> 1) + b; } else r >>= 1; b >>= 2; } return r; }
#endif
