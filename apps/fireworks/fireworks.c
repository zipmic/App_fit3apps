/* SPDX-License-Identifier: Apache-2.0 */
/* apps/fireworks/fireworks.c: Fireworks, touch the screen and a burst of colour pops out where the finger is. No goal, no score: for small children.
 *
 * - Each touch starts a burst: a disc that grows and fades, and six sparks that fly out and fade, in a random bright colour. Six bursts can be on screen at once; a new touch
 *   reuses the oldest. A short buzz at most every 0.3 s.
 * - The screen is kept on while it is used and given back 2 minutes after the last touch.
 * Animation: one 30 ms timer, positions and opacity from lv_tick_get differences. */
#include "ui.h"
#include "../_lib/applib.h"

#define FW_N 6                                                    /* bursts */
#define FW_SP 6                                                   /* sparks per burst */
#define FW_MS 800u                                                /* life of a burst */
#define FW_DISC 110                                               /* the disc's last diameter */
#define FW_FLY 70                                                 /* how far the sparks fly */
#define FW_SPARK 12
#define FW_AWAKE_MS 120000u
#define FW_NCOL 8

typedef struct {
    u32 rng, last_buzz, touch_t, next;
    u32 t0[FW_N];
    i32 cx[FW_N], cy[FW_N];
    u8 live[FW_N], hint, pad[1];
    Awake aw;
    lv_obj_t *surf, *disc[FW_N], *spark[FW_N][FW_SP], *l_hint;
    lv_timer_t *timer;
} Fw;

static const u16 FW_COL[FW_NCOL] = { 0xf800, 0xfd20, 0xffe0, 0x07e0, 0x07ff, 0x5d9f, 0xb81f, 0xf81f };
static const signed char FW_DX[FW_SP] = { 0, 55, 55, 0, -55, -55 }, FW_DY[FW_SP] = { -64, -32, 32, 64, 32, -32 };   /* six directions, length 64 */

static void fw_hide(Fw *s, u32 i) {
    s->live[i] = 0; lv_obj_add_flag(s->disc[i], FL_HIDDEN);
    for (u32 k = 0; k < FW_SP; k++) lv_obj_add_flag(s->spark[i][k], FL_HIDDEN);
}
static void fw_draw(Fw *s, u32 i, u32 el) {                       /* burst i at el ms of its life */
    u32 d = 16u + (FW_DISC - 16u) * el / FW_MS, opa = 255u - 255u * el / FW_MS, f = 8u + (FW_FLY - 8u) * el / FW_MS;
    lv_obj_set_size(s->disc[i], (i32)d, (i32)d); lv_obj_set_pos(s->disc[i], s->cx[i] - (i32)d / 2, s->cy[i] - (i32)d / 2);
    set_bg_opa(s->disc[i], opa / 2u);
    for (u32 k = 0; k < FW_SP; k++) {
        i32 x = s->cx[i] + FW_DX[k] * (i32)f / 64 - FW_SPARK / 2, y = s->cy[i] + FW_DY[k] * (i32)f / 64 - FW_SPARK / 2;
        lv_obj_set_pos(s->spark[i][k], x, y); set_bg_opa(s->spark[i][k], opa);
    }
}
static void fw_burst(Fw *s, i32 x, i32 y) {
    u32 i = s->next; s->next = (s->next + 1u) % FW_N;
    u16 c = FW_COL[rng_below(&s->rng, FW_NCOL)];
    s->cx[i] = x; s->cy[i] = y; s->t0[i] = lv_tick_get(); s->live[i] = 1;
    set_bg_color(s->disc[i], c); lv_obj_clear_flag(s->disc[i], FL_HIDDEN);
    for (u32 k = 0; k < FW_SP; k++) { set_bg_color(s->spark[i][k], c); lv_obj_clear_flag(s->spark[i][k], FL_HIDDEN); }
    fw_draw(s, i, 0);
}
static void fw_ev(lv_event_t *e) {
    Fw *s = (Fw *)lv_event_get_user_data(e);
    if (lv_event_get_code(e) != EV_PRESSED) return;
    i32 x, y; touch_xy(&x, &y); u32 now = lv_tick_get();
    if (s->hint) { s->hint = 0; lv_obj_add_flag(s->l_hint, FL_HIDDEN); }
    s->touch_t = now; awake_set(&s->aw, 1);
    fw_burst(s, x, y);
    if (now - s->last_buzz >= 300u) { s->last_buzz = now; motor_once(1, 1); }
}
static void fw_tick(lv_timer_t *t) {
    Fw *s = (Fw *)timer_user_data(t); u32 now = lv_tick_get();
    for (u32 i = 0; i < FW_N; i++) {
        if (!s->live[i]) continue;
        u32 el = now - s->t0[i];
        if (el >= FW_MS) fw_hide(s, i); else fw_draw(s, i, el);
    }
    if (s->aw.on && now - s->touch_t > FW_AWAKE_MS) awake_set(&s->aw, 0);
}
static void *fw_create(lv_obj_t *root) {
    Fw *s = (Fw *)app_malloc(sizeof(Fw)); if (!s) return 0;
    fill8(s, 0, sizeof(Fw)); s->rng = lv_tick_get() | 1u; s->hint = 1; s->last_buzz = lv_tick_get() - 1000u;
    s->surf = mk_box(root, 0, 0, SCREEN_W, SCREEN_H, 0, C_BLACK); lv_obj_add_event_cb(s->surf, fw_ev, 0, s);
    s->l_hint = mk_text(s->surf, 0, 180, SCREEN_W, FT_NAME, C_MUTED, ALIGN_CENTER, "Touch me!");
    for (u32 i = 0; i < FW_N; i++) {
        s->disc[i] = mk_box(s->surf, 0, 0, 16, 16, 0x7fff, C_WHITE); lv_obj_clear_flag(s->disc[i], FL_CLICKABLE);
        for (u32 k = 0; k < FW_SP; k++) { s->spark[i][k] = mk_box(s->surf, 0, 0, FW_SPARK, FW_SPARK, 0x7fff, C_WHITE); lv_obj_clear_flag(s->spark[i][k], FL_CLICKABLE); }
        fw_hide(s, i);
    }
    s->timer = lv_timer_create(fw_tick, 30, s);
    return s;
}
static int fw_back(void *st) { (void)st; return 0; }
static void fw_destroy(void *st) {
    Fw *s = (Fw *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    awake_set(&s->aw, 0); app_free(s);
}
APP_EXPORT(fireworks, "Fireworks", 0, fw_create, fw_back, fw_destroy)
