/* SPDX-License-Identifier: Apache-2.0 */
/* apps/pop/pop.c: Pop!, a one-minute tapping game for small children.
 *
 * - "Play" starts a 60 s round. A coloured shape (circle, square, rounded square, wide or tall pill) pops up somewhere; touch it before it goes away.
 * - It adapts: every hit makes the next shapes a little smaller and quicker, every miss makes them two steps easier again. It starts very easy (3 s, 120 px), and the hardest
 *   level is 0.7 s and 50 px. A shape is hit on the touch-down (PRESSED), and its touch area is 16 px bigger on every side than what is drawn: small fingers are not precise.
 * - Taps beside the shape do nothing. The back gesture during a round ends the round (shows the result) instead of leaving the app, so a stray swipe does not throw the child out.
 * - The result: hits, the best score (kept in /user/pop.sav, written 3 s after it changes and on closing). "Play again" appears after 1.5 s, so the last taps of a round do not
 *   start the next one.
 * - The screen-off check is switched off (wm_set_screen_off_disabled) only during a round, and given back as found when it ends and on closing.
 * Times come from lv_tick_get differences. Randomness: xorshift32 stirred with the tick (as src/watch/apps/dice.c). */
#include "ui.h"

#define wm_set_screen_off_disabled(v) F(0x2c224d60, void, (u32))(v) /* knowledge/functions.csv: wm+0xe7; always put the old value back */
#define wm_get_screen_off_disabled() F(0x2c224d6c, u32, (void))()

#define PO_PATH "/user/pop.sav"
#define PO_MAGIC 0x31504f50u                                      /* "POP1" */
#define PO_ROUND_MS 60000u
#define PO_FIELD_Y 80                                             /* the play area: y 80..401 */
#define PO_FIELD_H (SCREEN_H - PO_FIELD_Y)
#define PO_PAD 16                                                 /* extra touch area around the drawn shape */
#define PO_POP_MS 150u                                            /* a hit shape flashes white this long */
#define PO_GAP_HIT 250u                                           /* pause before the next shape */
#define PO_GAP_MISS 400u
#define PO_FIRST_MS 600u
#define PO_AGAIN_MS 1500u
#define PO_LEVEL_MAX 14
#define PO_NCOL 8
#define PO_NKIND 5

enum { ST_MENU, ST_PLAY, ST_DONE };
enum { PH_GAP, PH_SHOW, PH_POP };

typedef struct { u32 magic, best; } PoFile;
typedef struct {
    u32 rng, best, score, misses, level, t0, ph_t, end_t, dirty_t, so_prev, life;
    u8 state, phase, col, kind, dirty, newbest, again_on, pad;
    lv_obj_t *field, *hit, *shape, *bar, *l_top, *l_score, *l_big, *l_mid, *l_best, *b_play, *l_play;
    lv_timer_t *timer;
    char t_top[TXT_MAX], t_score[TXT_MAX], t_big[TXT_MAX], t_mid[TXT_MAX], t_best[TXT_MAX], t_play[TXT_MAX];
} Po;

static const u16 PO_COL[PO_NCOL] = { 0xf800, 0xfd20, 0xffe0, 0x07e0, 0x07ff, 0x345f, 0xa81f, 0xf81f };

static u32 po_rand(Po *s) { u32 x = s->rng ^ lv_tick_get(); x ^= x << 13; x ^= x >> 17; x ^= x << 5; s->rng = x ? x : 0x9e3779b9u; return s->rng; }
static void po_flush(Po *s) { if (!s->dirty) return; s->dirty = 0; PoFile f; f.magic = PO_MAGIC; f.best = s->best; blob_save(PO_PATH, &f, sizeof f); }
static void po_show(lv_obj_t *o, int on) { if (on) lv_obj_clear_flag(o, FL_HIDDEN); else lv_obj_add_flag(o, FL_HIDDEN); }
static u32 po_window(u32 level) { return 3000u - 164u * level; }     /* level 0: 3000 ms .. level 14: 704 ms */
static u32 po_size(u32 level) { return 120u - 5u * level; }          /* 120 .. 50 px */

static void po_best_text(Po *s) {
    char b[TXT_MAX], *e = put(b, s->newbest ? "New best! " : "Best ");
    putn(e, s->best, 1); set_txt(s->l_best, s->t_best, b);
}
static void po_screen(Po *s) {                                     /* show the widgets of the current state */
    int play = s->state == ST_PLAY;
    po_show(s->l_score, play); po_show(s->bar, play);
    po_show(s->l_big, s->state == ST_DONE); po_show(s->l_mid, !play); po_show(s->l_best, !play);
    po_show(s->b_play, s->state == ST_MENU || (s->state == ST_DONE && s->again_on));
    if (!play) { po_show(s->hit, 0); set_txt(s->l_top, s->t_top, "Pop!"); }
    if (s->state == ST_MENU) { set_txt(s->l_mid, s->t_mid, "Touch the\nshapes!"); set_txt(s->l_play, s->t_play, "Play"); }
    if (s->state == ST_DONE) { set_txt(s->l_mid, s->t_mid, s->score == 1 ? "hit" : "hits"); set_txt(s->l_play, s->t_play, "Play again"); }
    po_best_text(s);
}
static void po_spawn(Po *s) {
    u32 sz = po_size(s->level), w = sz, h = sz, k = po_rand(s) % PO_NKIND, c = po_rand(s) % (PO_NCOL - 1u);
    if (c >= s->col) c++;                                          /* never the same colour twice in a row */
    s->col = (u8)c; s->kind = (u8)k;
    if (k == 3) { w = sz * 3u / 2u; h = sz * 2u / 3u; }             /* wide pill */
    if (k == 4) { w = sz * 2u / 3u; h = sz * 3u / 2u; }             /* tall pill */
    u32 hw = w + 2u * PO_PAD, hh = h + 2u * PO_PAD;
    u32 x = po_rand(s) % (SCREEN_W - hw + 1u), y = po_rand(s) % (PO_FIELD_H - hh + 1u);
    lv_obj_set_size(s->hit, (i32)hw, (i32)hh); lv_obj_set_pos(s->hit, (i32)x, (i32)y);
    lv_obj_set_size(s->shape, (i32)w, (i32)h); lv_obj_set_pos(s->shape, PO_PAD, PO_PAD);
    set_radius(s->shape, k == 1 ? 6 : k == 2 ? (i32)(sz / 4u) : 100);
    set_bg_color(s->shape, PO_COL[c]);
    po_show(s->hit, 1);
    s->phase = PH_SHOW; s->ph_t = lv_tick_get(); s->life = po_window(s->level);
}
static void po_start(Po *s) {
    if (s->state != ST_PLAY) wm_set_screen_off_disabled(1);
    s->state = ST_PLAY; s->score = s->misses = s->level = 0; s->newbest = 0; s->again_on = 0;
    s->t0 = s->ph_t = lv_tick_get(); s->phase = PH_GAP; s->life = PO_FIRST_MS;
    set_txt(s->l_score, s->t_score, "0"); set_txt(s->l_top, s->t_top, "1:00");
    lv_obj_set_width(s->bar, SCREEN_W - 2);
    po_screen(s);
}
static void po_end(Po *s) {
    if (s->state != ST_PLAY) return;
    wm_set_screen_off_disabled(s->so_prev);
    s->state = ST_DONE; s->end_t = lv_tick_get(); s->again_on = 0;
    if (s->score > s->best) { s->best = s->score; s->newbest = 1; s->dirty = 1; s->dirty_t = s->end_t; }
    char b[TXT_MAX]; putn(b, s->score, 1); set_txt(s->l_big, s->t_big, b);
    po_screen(s); motor_once(4, 1);
}

static void po_ev(lv_event_t *e) {
    Po *s = (Po *)lv_event_get_user_data(e); lv_obj_t *t = lv_event_get_target(e); u32 code = lv_event_get_code(e);
    if (t == s->hit) {
        if (code != EV_PRESSED || s->state != ST_PLAY || s->phase != PH_SHOW) return;
        s->score++; if (s->level < PO_LEVEL_MAX) s->level++;
        char b[TXT_MAX]; putn(b, s->score, 1); set_txt(s->l_score, s->t_score, b);
        set_bg_color(s->shape, C_WHITE); s->phase = PH_POP; s->ph_t = lv_tick_get();
        motor_once(1, 1);
        return;
    }
    if (code != EV_CLICKED) return;
    if (t == s->b_play && (s->state == ST_MENU || (s->state == ST_DONE && s->again_on))) { motor_once(1, 1); po_start(s); }
}
static void po_tick(lv_timer_t *tm) {
    Po *s = (Po *)timer_user_data(tm); u32 now = lv_tick_get();
    if (s->state == ST_PLAY) {
        u32 el = now - s->t0;
        if (el >= PO_ROUND_MS) { po_end(s); return; }
        u32 left = PO_ROUND_MS - el; char b[TXT_MAX]; fmt_dur(b, (left + 999u) / 1000u); set_txt(s->l_top, s->t_top, b);
        lv_obj_set_width(s->bar, (i32)(1u + (SCREEN_W - 3u) * (left / 100u) / (PO_ROUND_MS / 100u)));
        u32 d = now - s->ph_t;
        if (s->phase == PH_SHOW && d >= s->life) {                 /* missed: two levels easier */
            s->misses++; s->level = s->level > 2 ? s->level - 2 : 0;
            po_show(s->hit, 0); s->phase = PH_GAP; s->ph_t = now; s->life = PO_GAP_MISS;
        } else if (s->phase == PH_POP && d >= PO_POP_MS) {
            po_show(s->hit, 0); s->phase = PH_GAP; s->ph_t = now; s->life = PO_GAP_HIT;
        } else if (s->phase == PH_GAP && d >= s->life) po_spawn(s);
    }
    if (s->state == ST_DONE && !s->again_on && now - s->end_t >= PO_AGAIN_MS) { s->again_on = 1; po_show(s->b_play, 1); }
    if (s->dirty && now - s->dirty_t > 3000u) po_flush(s);
}
static void *po_create(lv_obj_t *root) {
    Po *s = (Po *)app_malloc(sizeof(Po)); if (!s) return 0;
    fill8(s, 0, sizeof(Po)); s->rng = lv_tick_get() | 1u; s->col = PO_NCOL - 1u;
    PoFile f; if (blob_load(PO_PATH, &f, sizeof f) && f.magic == PO_MAGIC && f.best < 1000u) s->best = f.best;
    s->l_top = mk_text(root, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "Pop!");
    s->l_score = mk_text(root, 0, 32, SCREEN_W, FT_NAME, C_WHITE, ALIGN_CENTER, "0");
    s->bar = mk_box(root, 1, 72, SCREEN_W - 2, 4, 2, C_BTN); lv_obj_clear_flag(s->bar, FL_CLICKABLE);
    s->field = mk_box(root, 0, PO_FIELD_Y, SCREEN_W, PO_FIELD_H, 0, C_BLACK); lv_obj_clear_flag(s->field, FL_CLICKABLE);
    s->hit = mk_box(s->field, 0, 0, 10, 10, 0, C_BLACK); set_bg_opa(s->hit, 0);
    s->shape = mk_box(s->hit, 0, 0, 10, 10, 100, C_WHITE); lv_obj_clear_flag(s->shape, FL_CLICKABLE);
    lv_obj_add_event_cb(s->hit, po_ev, 0, s);
    s->l_big = mk_text(root, 0, 100, SCREEN_W, FT_HUGE, C_WHITE, ALIGN_CENTER, "0");
    s->l_mid = mk_text(root, 0, 192, SCREEN_W, FT_NAME, C_WHITE, ALIGN_CENTER, "");
    s->l_best = mk_text(root, 0, 290, SCREEN_W, FT_BTN, C_MUTED, ALIGN_CENTER, "");
    s->b_play = mk_pill(root, 1, 344, SCREEN_W - 2, "", &s->l_play, po_ev, s);
    s->so_prev = wm_get_screen_off_disabled();
    po_screen(s);
    s->timer = lv_timer_create(po_tick, 20, s);
    return s;
}
static int po_back(void *st) { Po *s = (Po *)st; if (s->state != ST_PLAY) return 0; po_end(s); return 1; }
static void po_destroy(void *st) {
    Po *s = (Po *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    if (s->state == ST_PLAY) { wm_set_screen_off_disabled(s->so_prev); if (s->score > s->best) { s->best = s->score; s->dirty = 1; } }
    po_flush(s); app_free(s);
}
APP_EXPORT(pop, "Pop!", 0, po_create, po_back, po_destroy)
