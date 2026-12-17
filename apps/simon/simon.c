/* SPDX-License-Identifier: Apache-2.0 */
/* apps/simon/simon.c: Simon, the colour-sequence memory game, made kind for small children.
 *
 * - Four big pads. The watch lights a sequence, then it is your turn to touch the same pads in the same order. Every touched pad lights up and buzzes.
 * - Right: the sequence gets one step longer, and a little faster. Wrong: a long buzz, all pads flash, and the sequence gets one step SHORTER (never below 1) and is shown again.
 *   There is no game over: it simply gets easier or harder.
 * - "Level" is the length now; "Best" the longest sequence ever completed (/user/simon.sav). One minute without a touch on your turn ends the game.
 * - The screen is kept on while a game runs. */
#include "ui.h"
#include "../_lib/applib.h"

#define SI_PATH "/user/simon.sav"
#define SI_MAGIC 0x314d4953u                                      /* "SIM1" */
#define SI_MAX 64
#define SI_GAP 200u
#define SI_PRESS_MS 250u
#define SI_NEXT_MS 700u
#define SI_WRONG_MS 600u
#define SI_IDLE_MS 60000u

enum { ST_IDLE, ST_SHOW, ST_INPUT, ST_NEXT, ST_WRONG };
typedef struct { u32 magic, best; } SiFile;
typedef struct {
    u32 rng, len, pos, best, ph_t, lit_t, dirty_t;
    u8 seq[SI_MAX];
    u8 state, lit, dirty, pad[1];
    Awake aw;
    lv_obj_t *pad_o[4], *l_top, *l_stat, *b_start;
    lv_timer_t *timer;
    char t_top[TXT_MAX], t_stat[TXT_MAX];
} Si;

static const u16 SI_DIM[4] = { 0x0300, 0x7800, 0x7bc0, 0x000f }, SI_LIT[4] = { 0x07e0, 0xf800, 0xffe0, 0x3a9f };

static void si_light(Si *s, u32 mask) {                            /* bit p: pad p lit */
    if (mask == s->lit) return;
    for (u32 p = 0; p < 4; p++) if (((mask ^ s->lit) >> p) & 1u) set_bg_color(s->pad_o[p], ((mask >> p) & 1u) ? SI_LIT[p] : SI_DIM[p]);
    s->lit = (u8)mask;
}
static u32 si_on_ms(Si *s) { u32 d = 25u * s->len; return d >= 350u ? 250u : 600u - d; }
static void si_top(Si *s) {
    char b[TXT_MAX], *e = b;
    if (s->state != ST_IDLE) { e = put(e, "Level "); e = putn(e, s->len, 1); e = put(e, "   "); }
    e = put(e, "Best "); putn(e, s->best, 1); set_txt(s->l_top, s->t_top, b);
}
static void si_state(Si *s, u32 st, const char *msg) {
    s->state = (u8)st; s->ph_t = lv_tick_get(); s->pos = 0;
    if (st == ST_IDLE) { awake_set(&s->aw, 0); lv_obj_clear_flag(s->b_start, FL_HIDDEN); } else { awake_set(&s->aw, 1); lv_obj_add_flag(s->b_start, FL_HIDDEN); }
    if (msg) set_txt(s->l_stat, s->t_stat, msg);
    si_light(s, st == ST_WRONG ? 15u : 0u);
    si_top(s);
}
static void si_grow(Si *s) { if (s->len < SI_MAX) { s->seq[s->len] = (u8)rng_below(&s->rng, 4); s->len++; } }
static void si_ev(lv_event_t *e) {
    Si *s = (Si *)lv_event_get_user_data(e); lv_obj_t *t = lv_event_get_target(e); u32 code = lv_event_get_code(e);
    if (t == s->b_start) {
        if (code != EV_CLICKED || s->state != ST_IDLE) return;
        motor_once(1, 1); s->len = 0; si_grow(s); si_state(s, ST_SHOW, "Watch"); return;
    }
    if (code != EV_PRESSED || s->state != ST_INPUT) return;
    u32 p = 0; while (p < 4 && s->pad_o[p] != t) p++;
    if (p == 4) return;
    s->ph_t = lv_tick_get();                                        /* a touch: the idle minute starts again */
    if (s->seq[s->pos] != p) {
        motor_once(4, 1); if (s->len > 1) s->len--;
        si_state(s, ST_WRONG, "Oops! Again"); return;
    }
    motor_once(1, 1); si_light(s, 1u << p); s->lit_t = lv_tick_get();
    if (++s->pos == s->len) {
        if (s->len > s->best) { s->best = s->len; s->dirty = 1; s->dirty_t = lv_tick_get(); }
        si_state(s, ST_NEXT, "Yes!"); si_light(s, 1u << p);
    }
}
static void si_tick(lv_timer_t *tm) {
    Si *s = (Si *)timer_user_data(tm); u32 now = lv_tick_get(), el = now - s->ph_t;
    if (s->state == ST_SHOW) {
        u32 on = si_on_ms(s), step = el / (on + SI_GAP);
        if (step >= s->len) si_state(s, ST_INPUT, "Your turn");
        else si_light(s, el % (on + SI_GAP) < on ? 1u << s->seq[step] : 0u);
    } else if (s->state == ST_INPUT) {
        if (s->lit && now - s->lit_t >= SI_PRESS_MS) si_light(s, 0);
        if (el >= SI_IDLE_MS) si_state(s, ST_IDLE, "Simon");
    } else if (s->state == ST_NEXT) {
        if (s->lit && now - s->lit_t >= SI_PRESS_MS) si_light(s, 0);
        if (el >= SI_NEXT_MS) { si_grow(s); si_state(s, ST_SHOW, "Watch"); }
    } else if (s->state == ST_WRONG) {
        if (el >= SI_WRONG_MS) si_state(s, ST_SHOW, "Watch");
    }
    if (s->dirty && now - s->dirty_t > 3000u) { s->dirty = 0; SiFile f; f.magic = SI_MAGIC; f.best = s->best; blob_save(SI_PATH, &f, sizeof f); }
}
static void *si_create(lv_obj_t *root) {
    Si *s = (Si *)app_malloc(sizeof(Si)); if (!s) return 0;
    fill8(s, 0, sizeof(Si)); s->rng = lv_tick_get() | 1u;
    SiFile f; if (blob_load(SI_PATH, &f, sizeof f) && f.magic == SI_MAGIC && f.best <= SI_MAX) s->best = f.best;
    s->l_top = mk_text(root, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    s->l_stat = mk_text(root, 0, 30, SCREEN_W, FT_BTN, C_WHITE, ALIGN_CENTER, "Simon");
    for (u32 p = 0; p < 4; p++) { s->pad_o[p] = mk_box(root, (p & 1u) ? 130 : 4, (p & 2u) ? 204 : 64, 122, 134, 26, SI_DIM[p]); lv_obj_add_event_cb(s->pad_o[p], si_ev, 0, s); }
    s->b_start = mk_pill(root, 1, 344, SCREEN_W - 2, "Start", 0, si_ev, s);
    si_state(s, ST_IDLE, 0);
    s->timer = lv_timer_create(si_tick, 20, s);
    return s;
}
static int si_back(void *st) { Si *s = (Si *)st; if (s->state == ST_IDLE) return 0; si_state(s, ST_IDLE, "Simon"); return 1; }
static void si_destroy(void *st) {
    Si *s = (Si *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    awake_set(&s->aw, 0);
    if (s->dirty) { SiFile f; f.magic = SI_MAGIC; f.best = s->best; blob_save(SI_PATH, &f, sizeof f); }
    app_free(s);
}
APP_EXPORT(simon, "Simon", 0, si_create, si_back, si_destroy)
