/* SPDX-License-Identifier: Apache-2.0 */
/* apps/dicebag/dicebag.c: Dice Bag, coins, game dice, who starts and two teams.
 *
 * - Left pill: what to throw: Coin, d4, d6, d8, d10, d12, d20, d100, Starter (who starts: one of N players), Teams (N players into two teams).
 * - Right pill: how many: 1-4 coins or dice, 2-8 players for Starter, 4-12 players for Teams.
 * - Tap the middle to throw: the values flicker for 0.6 s, then settle (a short buzz at the start, a long one at the end). Two or more dice show their sum; one d20 shows
 *   "Critical!" on a 20 and "Fumble!" on a 1.
 * - Teams: the players 1..N are shuffled (Fisher-Yates) and split in two halves, each shown in order.
 * Randomness: xorshift32 stirred with the tick. The choices are kept in /user/dicebag.sav. */
#include "ui.h"
#include "../_lib/applib.h"

#define DB_PATH "/user/dicebag.sav"
#define DB_MAGIC 0x31474244u                                      /* "DBG1" */
#define DB_NMODE 10
#define DB_COIN 0
#define DB_STARTER 8
#define DB_TEAMS 9
#define DB_ANIM 6

typedef struct { u32 magic, mode; u8 cnt[DB_NMODE], pad[2]; } DbFile;
typedef struct {
    u32 rng, mode, dirty_t, val[4], nval;
    u8 cnt[DB_NMODE], anim, dirty, rolled, team[12];
    lv_obj_t *area, *card[4], *lab[4], *l_top, *l_sum, *b_mode, *l_mode, *b_cnt, *l_cnt;
    lv_timer_t *timer;
    char t_lab[4][TXT_MAX], t_sum[TXT_MAX], t_mode[TXT_MAX], t_cnt[TXT_MAX];
} Db;

static const u8 DB_SIDES[8] = { 2, 4, 6, 8, 10, 12, 20, 100 };
static const char *const DB_NAME[DB_NMODE] = { "Coin", "d4", "d6", "d8", "d10", "d12", "d20", "d100", "Starter", "Teams" };
static const u8 DB_MIN[DB_NMODE] = { 1, 1, 1, 1, 1, 1, 1, 1, 2, 4 }, DB_MAX[DB_NMODE] = { 4, 4, 4, 4, 4, 4, 4, 4, 8, 12 }, DB_DEF[DB_NMODE] = { 1, 2, 2, 1, 1, 1, 1, 1, 4, 6 };

static void db_show(lv_obj_t *o, int on) { if (on) lv_obj_clear_flag(o, FL_HIDDEN); else lv_obj_add_flag(o, FL_HIDDEN); }
static u32 db_cards(Db *s) { return s->mode == DB_TEAMS ? 2u : s->mode == DB_STARTER ? 1u : s->cnt[s->mode]; }
static void db_place(Db *s, u32 i, i32 x, i32 y, i32 w, i32 h, const void *font, i32 fh) {
    lv_obj_set_size(s->card[i], w, h); lv_obj_set_pos(s->card[i], x, y);
    lv_obj_set_width(s->lab[i], w); lv_obj_set_pos(s->lab[i], 0, (h - fh) / 2); set_text_font(s->lab[i], font);
}
static void db_layout(Db *s) {
    u32 n = db_cards(s), coin = s->mode == DB_COIN;
    for (u32 i = 0; i < 4; i++) db_show(s->card[i], i < n);
    if (s->mode == DB_TEAMS) { db_place(s, 0, 4, 56, 248, 110, FT_SMALL, 56); db_place(s, 1, 4, 178, 248, 110, FT_SMALL, 56); }
    else if (n == 1) db_place(s, 0, 28, 64, 200, 200, coin ? FT_NAME : FT_HUGE, coin ? 34 : 88);
    else for (u32 i = 0; i < n; i++) {
        i32 y = n == 2 ? 104 : (i < 2 ? 52 : 180);
        db_place(s, i, (i & 1u) ? 130 : 4, y, 122, 122, coin ? FT_BTN : FT_POINT, coin ? 30 : 46);
    }
}
static void db_pills(Db *s) {
    set_txt(s->l_mode, s->t_mode, DB_NAME[s->mode]);
    char b[TXT_MAX], *e = putn(b, s->cnt[s->mode], 1); u32 c = s->cnt[s->mode];
    put(e, s->mode >= DB_STARTER ? " players" : s->mode == DB_COIN ? (c == 1 ? " coin" : " coins") : (c == 1 ? " die" : " dice"));
    set_txt(s->l_cnt, s->t_cnt, b);
}
static void db_teams_text(Db *s, u32 t, char *b) {                /* "Team A\n1 4 6" */
    u32 n = s->cnt[DB_TEAMS], h = (n + 1u) / 2u, from = t ? h : 0, to = t ? n : h;
    char *e = put(b, t ? "Team B\n" : "Team A\n");
    for (u32 i = from; i < to; i++) { e = putn(e, s->team[i], 1); if (i + 1 < to) e = put(e, " "); }
}
static void db_texts(Db *s) {
    char b[TXT_MAX];
    for (u32 i = 0; i < db_cards(s); i++) {
        if (s->mode == DB_TEAMS) { if (s->rolled && !s->anim) db_teams_text(s, i, b); else put(b, i ? "Team B\n-" : "Team A\n-"); }
        else if (!s->rolled) put(b, "-");
        else if (s->mode == DB_COIN) put(b, s->val[i] == 1 ? "Heads" : "Tails");
        else putn(b, s->val[i], 1);
        set_txt(s->lab[i], s->t_lab[i], b);
    }
    b[0] = 0;
    if (s->rolled && !s->anim) {
        if (s->mode == DB_STARTER) { char *e = put(b, "Player "); e = putn(e, s->val[0], 1); put(e, " starts"); }
        else if (s->mode == 6 && s->cnt[6] == 1) put(b, s->val[0] == 20 ? "Critical!" : s->val[0] == 1 ? "Fumble!" : "");
        else if (s->mode != DB_COIN && s->mode != DB_TEAMS && s->cnt[s->mode] > 1) {
            u32 sum = 0; for (u32 i = 0; i < s->cnt[s->mode]; i++) sum += s->val[i];
            char *e = put(b, "Sum "); putn(e, sum, 1);
        }
    }
    set_txt(s->l_sum, s->t_sum, b);
}
static void db_throw(Db *s) {                                     /* one frame: new values */
    if (s->mode == DB_TEAMS) {
        u32 n = s->cnt[DB_TEAMS];
        for (u32 i = 0; i < n; i++) s->team[i] = (u8)(i + 1u);
        for (u32 i = n - 1u; i > 0; i--) { u32 j = rng_below(&s->rng, i + 1u); u8 t = s->team[i]; s->team[i] = s->team[j]; s->team[j] = t; }
        u32 h = (n + 1u) / 2u;                                      /* each half in order */
        for (u32 a = 0; a < n; a++) for (u32 b = a + 1; b < n; b++) if ((a < h) == (b < h) && s->team[b] < s->team[a]) { u8 t = s->team[a]; s->team[a] = s->team[b]; s->team[b] = t; }
        return;
    }
    u32 sides = s->mode == DB_STARTER ? s->cnt[DB_STARTER] : DB_SIDES[s->mode];
    for (u32 i = 0; i < db_cards(s); i++) s->val[i] = rng_below(&s->rng, sides) + 1u;
}
static void db_changed(Db *s) { s->rolled = 0; s->anim = 0; s->dirty = 1; s->dirty_t = lv_tick_get(); db_layout(s); db_pills(s); db_texts(s); }
static void db_ev(lv_event_t *e) {
    Db *s = (Db *)lv_event_get_user_data(e); lv_obj_t *t = lv_event_get_target(e);
    if (lv_event_get_code(e) != EV_CLICKED) return;
    motor_once(1, 1);
    if (t == s->b_mode) { s->mode = (s->mode + 1u) % DB_NMODE; db_changed(s); }
    else if (t == s->b_cnt) { u32 c = s->cnt[s->mode] + 1u; s->cnt[s->mode] = (u8)(c > DB_MAX[s->mode] ? DB_MIN[s->mode] : c); db_changed(s); }
    else if (t == s->area) { s->rolled = 1; s->anim = DB_ANIM; db_throw(s); db_texts(s); }
}
static void db_tick(lv_timer_t *tm) {
    Db *s = (Db *)timer_user_data(tm);
    if (s->anim) { db_throw(s); if (--s->anim == 0) motor_once(4, 1); db_texts(s); }
    if (s->dirty && lv_tick_get() - s->dirty_t > 3000u) {
        s->dirty = 0; DbFile f; fill8(&f, 0, sizeof f); f.magic = DB_MAGIC; f.mode = s->mode; mcopy(f.cnt, s->cnt, DB_NMODE); blob_save(DB_PATH, &f, sizeof f);
    }
}
static void *db_create(lv_obj_t *root) {
    Db *s = (Db *)app_malloc(sizeof(Db)); if (!s) return 0;
    fill8(s, 0, sizeof(Db)); s->rng = lv_tick_get() | 1u; s->mode = 6; mcopy(s->cnt, DB_DEF, DB_NMODE);
    DbFile f;
    if (blob_load(DB_PATH, &f, sizeof f) && f.magic == DB_MAGIC && f.mode < DB_NMODE) {
        int ok = 1; for (u32 i = 0; i < DB_NMODE; i++) if (f.cnt[i] < DB_MIN[i] || f.cnt[i] > DB_MAX[i]) ok = 0;
        if (ok) { s->mode = f.mode; mcopy(s->cnt, f.cnt, DB_NMODE); }
    }
    s->l_top = mk_text(root, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "Dice Bag");
    s->area = mk_box(root, 0, 40, SCREEN_W, 254, 0, C_BLACK); lv_obj_add_event_cb(s->area, db_ev, 0, s);
    for (u32 i = 0; i < 4; i++) {
        s->card[i] = mk_box(s->area, 0, 0, 10, 10, 26, C_WHITE); lv_obj_clear_flag(s->card[i], FL_CLICKABLE);
        s->lab[i] = mk_text(s->card[i], 0, 0, 10, FT_NAME, C_BLACK, ALIGN_CENTER, "-");
    }
    s->l_sum = mk_text(root, 0, 300, SCREEN_W, FT_BTN, C_SERVE, ALIGN_CENTER, "");
    s->b_mode = mk_pill(root, 1, 344, 100, "", &s->l_mode, db_ev, s);
    s->b_cnt = mk_pill(root, 105, 344, 150, "", &s->l_cnt, db_ev, s);
    set_text_font(s->l_cnt, FT_SMALL); lv_obj_set_pos(s->l_cnt, 0, 15);   /* "12 players" needs the smaller font */
    db_layout(s); db_pills(s); db_texts(s);
    s->timer = lv_timer_create(db_tick, 100, s);
    return s;
}
static int db_back(void *st) { (void)st; return 0; }
static void db_destroy(void *st) {
    Db *s = (Db *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    if (s->dirty) { DbFile f; fill8(&f, 0, sizeof f); f.magic = DB_MAGIC; f.mode = s->mode; mcopy(f.cnt, s->cnt, DB_NMODE); blob_save(DB_PATH, &f, sizeof f); }
    app_free(s);
}
APP_EXPORT(dicebag, "Dice Bag", 0, db_create, db_back, db_destroy)
