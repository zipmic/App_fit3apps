/* SPDX-License-Identifier: Apache-2.0 */
/* apps/reaction/reaction.c: Reaction, how fast can you touch the screen when it turns green?
 *
 * - Touch to start: the screen turns red ("Wait..."), then after a random 1.5-4.5 s green ("Tap!"). Touch it: the time in milliseconds, the average of the last five and the best.
 * - Touching while it is red, or less than 80 ms after green (that is a guess, not a reaction), is "Too soon!".
 * - The time runs from the moment the app sets the green colour to the touch-down, measured with lv_tick_get; it includes the display's own delay (about one frame), so times
 *   are a little longer than a lab test would give. The best time is kept in /user/reaction.sav. */
#include "ui.h"
#include "../_lib/applib.h"

#define RE_PATH "/user/reaction.sav"
#define RE_MAGIC 0x31414552u                                      /* "REA1" */
#define RE_MIN_WAIT 1500u
#define RE_RAND_WAIT 3000u
#define RE_GUESS_MS 80u
#define RE_LOCK_MS 600u                                           /* after a result or "Too soon!", touches are ignored this long */
#define RE_RED 0xc800
#define RE_GREEN 0x07e0
#define RE_ORANGE 0xfc00

enum { ST_IDLE, ST_WAIT, ST_GO, ST_RESULT, ST_EARLY };
typedef struct { u32 magic, best; } ReFile;
typedef struct {
    u32 rng, ph_t, wait, go_t, best, last[5], n, dirty_t;
    u8 state, dirty, pad[2];
    lv_obj_t *surf, *l_top, *l_word, *l_ms, *l_unit, *l_sub;
    lv_timer_t *timer;
    char t_word[TXT_MAX], t_ms[TXT_MAX], t_sub[TXT_MAX];
} Re;

static void re_show(lv_obj_t *o, int on) { if (on) lv_obj_clear_flag(o, FL_HIDDEN); else lv_obj_add_flag(o, FL_HIDDEN); }
static void re_sub(Re *s) {
    char b[TXT_MAX], *e = b;
    if (s->n) { u32 sum = 0, k = s->n < 5 ? s->n : 5; for (u32 i = 0; i < k; i++) sum += s->last[i]; e = put(e, "Avg "); e = putn(e, sum / k, 1); e = put(e, "   "); }
    if (s->best) { e = put(e, "Best "); putn(e, s->best, 1); } else *e = 0;
    set_txt(s->l_sub, s->t_sub, b);
}
static void re_state(Re *s, u32 st) {
    static const u16 BG[5] = { C_BLACK, RE_RED, RE_GREEN, C_BLACK, RE_ORANGE };
    static const char *const WORD[5] = { "Touch to start", "Wait...", "Tap!", "", "Too soon!" };
    s->state = (u8)st; s->ph_t = lv_tick_get();
    set_bg_color(s->surf, BG[st]);
    set_txt(s->l_word, s->t_word, WORD[st]); re_show(s->l_word, st != ST_RESULT);
    set_text_color(s->l_word, st == ST_GO ? C_BLACK : C_WHITE);
    re_show(s->l_ms, st == ST_RESULT); re_show(s->l_unit, st == ST_RESULT); re_show(s->l_sub, st == ST_IDLE || st == ST_RESULT || st == ST_EARLY);
    if (st == ST_WAIT) s->wait = RE_MIN_WAIT + rng_below(&s->rng, RE_RAND_WAIT + 1u);
    if (st == ST_GO) s->go_t = s->ph_t;
    re_sub(s);
}
static void re_ev(lv_event_t *e) {
    Re *s = (Re *)lv_event_get_user_data(e);
    if (lv_event_get_code(e) != EV_PRESSED) return;
    u32 now = lv_tick_get(), dt = now - s->go_t;
    switch (s->state) {
    case ST_WAIT: motor_once(4, 1); re_state(s, ST_EARLY); return;
    case ST_GO:
        if (dt < RE_GUESS_MS) { motor_once(4, 1); re_state(s, ST_EARLY); return; }
        for (u32 i = 4; i > 0; i--) s->last[i] = s->last[i - 1];
        s->last[0] = dt; s->n++;
        if (!s->best || dt < s->best) { s->best = dt; s->dirty = 1; s->dirty_t = now; }
        { char b[TXT_MAX]; putn(b, dt, 1); set_txt(s->l_ms, s->t_ms, b); }
        motor_once(1, 1); re_state(s, ST_RESULT); return;
    default:
        if (s->state != ST_IDLE && now - s->ph_t < RE_LOCK_MS) return;
        re_state(s, ST_WAIT);
    }
}
static void re_tick(lv_timer_t *t) {
    Re *s = (Re *)timer_user_data(t); u32 now = lv_tick_get();
    if (s->state == ST_WAIT && now - s->ph_t >= s->wait) re_state(s, ST_GO);
    if (s->dirty && now - s->dirty_t > 3000u) { s->dirty = 0; ReFile f; f.magic = RE_MAGIC; f.best = s->best; blob_save(RE_PATH, &f, sizeof f); }
}
static void *re_create(lv_obj_t *root) {
    Re *s = (Re *)app_malloc(sizeof(Re)); if (!s) return 0;
    fill8(s, 0, sizeof(Re)); s->rng = lv_tick_get() | 1u;
    ReFile f; if (blob_load(RE_PATH, &f, sizeof f) && f.magic == RE_MAGIC && f.best < 60000u) s->best = f.best;
    s->surf = mk_box(root, 0, 0, SCREEN_W, SCREEN_H, 0, C_BLACK); lv_obj_add_event_cb(s->surf, re_ev, 0, s);
    s->l_top = mk_text(s->surf, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "Reaction");
    s->l_word = mk_text(s->surf, 0, 170, SCREEN_W, FT_NAME, C_WHITE, ALIGN_CENTER, "");
    s->l_ms = mk_text(s->surf, 0, 120, SCREEN_W, FT_HUGE, C_WHITE, ALIGN_CENTER, "0");
    s->l_unit = mk_text(s->surf, 0, 214, SCREEN_W, FT_BTN, C_MUTED, ALIGN_CENTER, "ms");
    s->l_sub = mk_text(s->surf, 0, 300, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    re_state(s, ST_IDLE);
    s->timer = lv_timer_create(re_tick, 5, s);
    return s;
}
static int re_back(void *st) { (void)st; return 0; }
static void re_destroy(void *st) {
    Re *s = (Re *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    if (s->dirty) { ReFile f; f.magic = RE_MAGIC; f.best = s->best; blob_save(RE_PATH, &f, sizeof f); }
    app_free(s);
}
APP_EXPORT(reaction, "Reaction", 0, re_create, re_back, re_destroy)
