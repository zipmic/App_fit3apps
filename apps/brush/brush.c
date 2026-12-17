/* SPDX-License-Identifier: Apache-2.0 */
/* apps/brush/brush.c: Toothbrush, a two-minute brushing timer for children.
 *
 * - Four cards are the four parts of the mouth: top left, top right, bottom right, bottom left (in that order, 30 s each). The card to brush now is blue with a bar that fills;
 *   finished ones turn green. A short buzz when it is time to move on, a long one at the end.
 * - "Start", then "Pause" / "Resume". Back during brushing stops it (the app stays). The screen is kept on while it runs.
 * - The end: "Well done!" and a star; the stars are counted in /user/brush.sav (written 3 s after the end and on closing). */
#include "ui.h"
#include "../_lib/applib.h"

#define BR_PATH "/user/brush.sav"
#define BR_MAGIC 0x31525242u                                      /* "BRR1" */
#define BR_PART_MS 30000u
#define BR_TOTAL_MS (4u * BR_PART_MS)
#define BR_BLUE 0x2c9f
#define BR_GREEN 0x2e48
#define BR_BAR_W 102

enum { ST_IDLE, ST_RUN, ST_PAUSE, ST_DONE };
typedef struct { u32 magic, stars; } BrFile;
typedef struct {
    u32 t0, pause_t, stars, dirty_t, part, bar;
    u8 state, dirty, pad[2];
    Awake aw;
    lv_obj_t *card[4], *fill[4], *l_top, *l_time, *l_msg, *b_go, *l_go;
    lv_timer_t *timer;
    char t_time[TXT_MAX], t_msg[TXT_MAX], t_go[TXT_MAX];
} Br;

static const u8 BR_ORDER[4] = { 0, 1, 3, 2 };                     /* card index of each part: top left, top right, bottom right, bottom left */
static const char *const BR_NAME[4] = { "Top\nleft", "Top\nright", "Bottom\nleft", "Bottom\nright" };

static void br_show(lv_obj_t *o, int on) { if (on) lv_obj_clear_flag(o, FL_HIDDEN); else lv_obj_add_flag(o, FL_HIDDEN); }
static void br_flush(Br *s) { if (!s->dirty) return; s->dirty = 0; BrFile f; f.magic = BR_MAGIC; f.stars = s->stars; blob_save(BR_PATH, &f, sizeof f); }
static void br_cards(Br *s) {                                      /* colours of the four cards for the current part (4 = all done) */
    for (u32 p = 0; p < 4; p++) {
        u32 c = BR_ORDER[p];
        set_bg_color(s->card[c], s->state == ST_IDLE ? C_CARD : p < s->part ? BR_GREEN : p == s->part ? BR_BLUE : C_CARD);
        br_show(s->fill[c], s->state != ST_IDLE && p == s->part);
    }
}
static void br_bar(Br *s, u32 w) { if (w == s->bar) return; s->bar = w; lv_obj_set_width(s->fill[BR_ORDER[s->part & 3]], (i32)(w ? w : 1)); }
static void br_time(Br *s, u32 left_ms) { char b[TXT_MAX]; fmt_dur(b, (left_ms + 999u) / 1000u); set_txt(s->l_time, s->t_time, b); }
static void br_set(Br *s, u32 st) {
    s->state = (u8)st;
    if (st == ST_IDLE) { s->part = 0; br_time(s, BR_TOTAL_MS); }
    if (st == ST_RUN) awake_set(&s->aw, 1); else awake_set(&s->aw, 0);
    br_show(s->l_time, st != ST_DONE); br_show(s->l_msg, st == ST_DONE);
    set_txt(s->l_go, s->t_go, st == ST_IDLE ? "Start" : st == ST_RUN ? "Pause" : st == ST_PAUSE ? "Resume" : "Again");
    if (st == ST_DONE) {
        char b[TXT_MAX], *e = put(b, "Well done!\n"); e = putn(e, s->stars, 1); put(e, s->stars == 1 ? " star" : " stars"); set_txt(s->l_msg, s->t_msg, b);
    }
    br_cards(s);
}
static void br_ev(lv_event_t *e) {
    Br *s = (Br *)lv_event_get_user_data(e);
    if (lv_event_get_code(e) != EV_CLICKED || lv_event_get_target(e) != s->b_go) return;
    u32 now = lv_tick_get(); motor_once(1, 1);
    if (s->state == ST_IDLE || s->state == ST_DONE) { br_set(s, ST_IDLE); s->t0 = now; s->bar = 0xffff; br_set(s, ST_RUN); br_bar(s, 0); }
    else if (s->state == ST_RUN) { s->pause_t = now; br_set(s, ST_PAUSE); }
    else { s->t0 += now - s->pause_t; br_set(s, ST_RUN); }
}
static void br_tick(lv_timer_t *t) {
    Br *s = (Br *)timer_user_data(t); u32 now = lv_tick_get();
    if (s->state == ST_RUN) {
        u32 el = now - s->t0;
        if (el >= BR_TOTAL_MS) { s->part = 4; s->stars++; s->dirty = 1; s->dirty_t = now; motor_once(4, 1); br_set(s, ST_DONE); }
        else {
            u32 p = el / BR_PART_MS;
            if (p != s->part) { s->part = p; s->bar = 0xffff; br_cards(s); motor_once(1, 1); }
            br_bar(s, (el % BR_PART_MS) * BR_BAR_W / BR_PART_MS);
            br_time(s, BR_TOTAL_MS - el);
        }
    }
    if (s->dirty && now - s->dirty_t > 3000u) br_flush(s);
}
static void *br_create(lv_obj_t *root) {
    Br *s = (Br *)app_malloc(sizeof(Br)); if (!s) return 0;
    fill8(s, 0, sizeof(Br));
    BrFile f; if (blob_load(BR_PATH, &f, sizeof f) && f.magic == BR_MAGIC && f.stars < 100000u) s->stars = f.stars;
    s->l_top = mk_text(root, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "Toothbrush");
    s->l_time = mk_text(root, 0, 32, SCREEN_W, FT_HUGE, C_WHITE, ALIGN_CENTER, "2:00");
    s->l_msg = mk_text(root, 0, 40, SCREEN_W, FT_NAME, C_WHITE, ALIGN_CENTER, "");
    for (u32 c = 0; c < 4; c++) {
        s->card[c] = mk_box(root, (c & 1u) ? 130 : 4, (c & 2u) ? 226 : 128, 122, 92, 26, C_CARD); lv_obj_clear_flag(s->card[c], FL_CLICKABLE);
        mk_text(s->card[c], 0, 8, 122, FT_SMALL, C_WHITE, ALIGN_CENTER, BR_NAME[c]);
        s->fill[c] = mk_box(s->card[c], 10, 72, 1, 10, 5, C_WHITE); lv_obj_clear_flag(s->fill[c], FL_CLICKABLE);
    }
    s->b_go = mk_pill(root, 1, 344, SCREEN_W - 2, "", &s->l_go, br_ev, s);
    br_set(s, ST_IDLE);
    s->timer = lv_timer_create(br_tick, 100, s);
    return s;
}
static int br_back(void *st) { Br *s = (Br *)st; if (s->state == ST_RUN || s->state == ST_PAUSE) { br_set(s, ST_IDLE); return 1; } return 0; }
static void br_destroy(void *st) {
    Br *s = (Br *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    awake_set(&s->aw, 0); br_flush(s); app_free(s);
}
APP_EXPORT(brush, "Toothbrush", 0, br_create, br_back, br_destroy)
