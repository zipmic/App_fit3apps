/* SPDX-License-Identifier: Apache-2.0 */
/* apps/g2048/g2048.c: 2048, slide the tiles; two equal tiles that meet become one with their sum.
 *
 * - Swipe on the board: left, right, up, down. Each move that changes the board adds a 2 (or, one time in ten, a 4) in a free cell. Score = the sum of the merged tiles.
 * - Swipes on the board stay on the board: the board clears LV_OBJ_FLAG_GESTURE_BUBBLE, so LVGL sends the gesture to the board and not to the screen, where the hub turns a
 *   right swipe into "back" (knowledge/input.md; untested on a watch). To leave the app, swipe right on the title or below the board.
 * - "New game" (hold it: a game in progress is not thrown away by one tap). Reaching 2048 shows "2048!"; play on. No move left: "Game over".
 * - The game, the score and the best score are kept in /user/2048.sav (3 s after a move and on closing), so a game continues after closing. */
#include "ui.h"
#include "../_lib/applib.h"

#define G_PATH "/user/2048.sav"
#define G_MAGIC 0x38343032u                                       /* "2048" */
#define G_CELL 58
#define G_GAP 4
#define G_X0 2
#define G_Y0 72

typedef struct { u32 magic, score, best; u8 cell[16]; } GFile;
typedef struct {
    u32 rng, score, best, dirty_t;
    u8 cell[16], shown[16];                                        /* exponent: 0 empty, 1 = 2, 2 = 4, ... 11 = 2048 */
    u8 dirty, won, over, pad[1];
    lv_obj_t *board, *tile[16], *lab[16], *l_top, *l_score, *b_new;
    lv_timer_t *timer;
    char t_top[TXT_MAX], t_score[TXT_MAX], t_lab[16][8];
} G;

static const u16 G_BG[18] = { 0x3186, 0xef7b, 0xef19, 0xf58f, 0xf4ac, 0xf3eb, 0xf2e7, 0xee6e, 0xee6c, 0xee4a, 0xee27, 0xee05,
                              0x3a3c, 0x2959, 0x7a1f, 0xa81f, 0xf81f, 0xf800 };

static void g_save(G *s) { s->dirty = 0; GFile f; f.magic = G_MAGIC; f.score = s->score; f.best = s->best; mcopy(f.cell, s->cell, 16); blob_save(G_PATH, &f, sizeof f); }
static void g_draw(G *s) {
    for (u32 i = 0; i < 16; i++) {
        u32 v = s->cell[i];
        if (v == s->shown[i]) continue;
        s->shown[i] = (u8)v;
        set_bg_color(s->tile[i], G_BG[v < 18 ? v : 17]);
        char b[8];
        if (v) { u32 n = 1u << v; putn(b, n, 1); } else b[0] = 0;
        set_txt(s->lab[i], s->t_lab[i], b);
        set_text_color(s->lab[i], v <= 2 ? 0x7b8c : C_WHITE);
        set_text_font(s->lab[i], v <= 6 ? FT_NAME : v <= 9 ? FT_BTN : FT_SMALL);   /* 2..64, 128..512, 1024+ */
    }
    char b[TXT_MAX], *e = put(b, "Score "); e = putn(e, s->score, 1); e = put(e, "  Best "); putn(e, s->best, 1); set_txt(s->l_score, s->t_score, b);
    set_txt(s->l_top, s->t_top, s->over ? "Game over" : s->won == 1 ? "2048!" : "2048");
}
static void g_spawn(G *s) {
    u32 free_n = 0; for (u32 i = 0; i < 16; i++) if (!s->cell[i]) free_n++;
    if (!free_n) return;
    u32 k = rng_below(&s->rng, free_n);
    for (u32 i = 0; i < 16; i++) if (!s->cell[i] && k-- == 0) { s->cell[i] = rng_below(&s->rng, 10) ? 1 : 2; break; }
}
static int g_line(G *s, u32 start, i32 step) {                    /* slide one line of four towards `start`; returns 1 if it changed */
    u8 v[4], o[4] = { 0, 0, 0, 0 }; u32 n = 0, k = 0; int changed = 0;
    for (u32 i = 0; i < 4; i++) { v[i] = s->cell[start + (i32)i * step]; if (v[i]) o[n++] = v[i]; }
    u8 r[4] = { 0, 0, 0, 0 };
    for (u32 i = 0; i < n; i++) {
        if (i + 1 < n && o[i] == o[i + 1]) { r[k] = (u8)(o[i] + 1); s->score += 1u << r[k]; if (r[k] == 11 && !s->won) s->won = 1; k++; i++; }
        else r[k++] = o[i];
    }
    for (u32 i = 0; i < 4; i++) { if (v[i] != r[i]) changed = 1; s->cell[start + (i32)i * step] = r[i]; }
    return changed;
}
static int g_can_move(G *s) {
    for (u32 i = 0; i < 16; i++) {
        if (!s->cell[i]) return 1;
        if ((i & 3u) < 3u && s->cell[i] == s->cell[i + 1]) return 1;
        if (i < 12 && s->cell[i] == s->cell[i + 4]) return 1;
    }
    return 0;
}
static void g_move(G *s, u32 dir) {
    if (s->over) return;
    int ch = 0;
    for (u32 j = 0; j < 4; j++) {
        if (dir == DIR_LEFT) ch |= g_line(s, j * 4, 1);
        else if (dir == DIR_RIGHT) ch |= g_line(s, j * 4 + 3, -1);
        else if (dir == DIR_UP) ch |= g_line(s, j, 4);
        else if (dir == DIR_DOWN) ch |= g_line(s, 12 + j, -4);
    }
    if (!ch) return;
    g_spawn(s);
    if (s->score > s->best) s->best = s->score;
    if (!g_can_move(s)) { s->over = 1; motor_once(4, 1); }
    s->dirty = 1; s->dirty_t = lv_tick_get();
    g_draw(s);
}
static void g_new(G *s) {
    fill8(s->cell, 0, 16); s->score = 0; s->won = 0; s->over = 0;
    g_spawn(s); g_spawn(s); s->dirty = 1; s->dirty_t = lv_tick_get(); g_draw(s);
}
static void g_ev(lv_event_t *e) {
    G *s = (G *)lv_event_get_user_data(e); lv_obj_t *t = lv_event_get_target(e); u32 code = lv_event_get_code(e);
    if (t == s->board && code == EV_GESTURE) { g_move(s, lv_indev_get_gesture_dir(lv_indev_get_act())); return; }
    if (t == s->b_new && code == EV_LONG_PRESSED) { motor_once(1, 1); g_new(s); }
}
static void g_tick(lv_timer_t *tm) { G *s = (G *)timer_user_data(tm); if (s->dirty && lv_tick_get() - s->dirty_t > 3000u) g_save(s); }
static void *g_create(lv_obj_t *root) {
    G *s = (G *)app_malloc(sizeof(G)); if (!s) return 0;
    fill8(s, 0, sizeof(G)); s->rng = lv_tick_get() | 1u;
    for (u32 i = 0; i < 16; i++) s->shown[i] = 0xff;
    s->l_top = mk_text(root, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "2048");
    s->l_score = mk_text(root, 0, 36, SCREEN_W, FT_SMALL, C_WHITE, ALIGN_CENTER, "");
    s->board = mk_box(root, G_X0, G_Y0, 4 * G_CELL + 5 * G_GAP, 4 * G_CELL + 5 * G_GAP, 14, 0x18e3);
    lv_obj_clear_flag(s->board, FL_GESTURE_BUBBLE);                /* the board's swipes are the game's, not the hub's back */
    lv_obj_add_event_cb(s->board, g_ev, 0, s);
    for (u32 i = 0; i < 16; i++) {
        s->tile[i] = mk_box(s->board, G_GAP + (i32)(i & 3u) * (G_CELL + G_GAP), G_GAP + (i32)(i >> 2) * (G_CELL + G_GAP), G_CELL, G_CELL, 10, G_BG[0]);
        lv_obj_clear_flag(s->tile[i], FL_CLICKABLE);
        s->lab[i] = mk_text(s->tile[i], 0, 12, G_CELL, FT_NAME, C_WHITE, ALIGN_CENTER, "");
    }
    s->b_new = mk_pill(root, 1, 344, SCREEN_W - 2, "Hold: new game", 0, g_ev, s);
    GFile f;
    if (blob_load(G_PATH, &f, sizeof f) && f.magic == G_MAGIC && f.score <= f.best) {
        int bad = 0; for (u32 i = 0; i < 16; i++) if (f.cell[i] > 17) bad = 1;
        if (!bad) { s->score = f.score; s->best = f.best; mcopy(s->cell, f.cell, 16); for (u32 i = 0; i < 16; i++) if (s->cell[i] >= 11) s->won = 1; s->over = (u8)!g_can_move(s); }
    }
    { int empty = 1; for (u32 i = 0; i < 16; i++) if (s->cell[i]) empty = 0; if (empty) g_new(s); else g_draw(s); }
    s->timer = lv_timer_create(g_tick, 500, s);
    return s;
}
static int g_back(void *st) { (void)st; return 0; }
static void g_destroy(void *st) {
    G *s = (G *)st;
    if (s->timer) { lv_timer_del(s->timer); s->timer = 0; }
    if (s->dirty) g_save(s);
    app_free(s);
}
APP_EXPORT(g2048, "2048", 0, g_create, g_back, g_destroy)
