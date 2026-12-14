/* SPDX-License-Identifier: Apache-2.0 */
/* apps/hello.c: Hello World, the check that the tool chain, the builder and the hub work end to end. Smaller than counter.c: no file.
 *
 * A card says "Hello, World!"; under it the time since the app was opened, updated by a timer. Tap the card or "Tap me": a short buzz and the tap count goes up. Nothing is saved. */
#include "ui.h"

typedef struct {
    u32 taps, t0;
    lv_obj_t *card, *msg, *l_up, *l_taps, *b_tap;
    lv_timer_t *timer;
    char t_up[TXT_MAX], t_taps[TXT_MAX];
} Hello;

static void hello_render(Hello *s) {
    char b[TXT_MAX], *e;
    e = put(b, "Open "); fmt_dur(e, (lv_tick_get() - s->t0) / 1000u); set_txt(s->l_up, s->t_up, b);
    e = put(b, "Taps: "); putn(e, s->taps, 1); set_txt(s->l_taps, s->t_taps, b);
}
static void hello_click(lv_event_t *e) {
    Hello *s = (Hello *)lv_event_get_user_data(e); lv_obj_t *t = lv_event_get_target(e);
    if (lv_event_get_code(e) != EV_CLICKED) return;
    if (t == s->card || t == s->msg || t == s->b_tap) { if (s->taps < 99999) s->taps++; motor_once(1, 1); }
    hello_render(s);
}
static void hello_tick(lv_timer_t *t) { hello_render((Hello *)timer_user_data(t)); }
static void *hello_create(lv_obj_t *root) {
    Hello *s = (Hello *)app_malloc(sizeof(Hello)); if (!s) return 0;
    fill8(s, 0, sizeof(Hello)); s->t0 = lv_tick_get();
    mk_text(root, 0, 8, SCREEN_W, FT_SMALL, C_MUTED, ALIGN_CENTER, "Hello");
    s->card = mk_box(root, 1, 42, 254, 290, 26, C_CARD); lv_obj_add_event_cb(s->card, hello_click, 0, s);
    s->msg = mk_text(s->card, 0, 96, 254, FT_NAME, C_WHITE, ALIGN_CENTER, "Hello, World!");
    s->l_up = mk_text(s->card, 0, 160, 254, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    s->l_taps = mk_text(s->card, 0, 238, 254, FT_SMALL, C_MUTED, ALIGN_CENTER, "");
    s->b_tap = mk_pill(root, 6, 344, 244, "Tap me", 0, hello_click, s);
    s->timer = lv_timer_create(hello_tick, 1000, s);
    hello_render(s);
    return s;
}
static int hello_back(void *st) { (void)st; return 0; }
static void hello_destroy(void *st) { Hello *s = (Hello *)st; if (s->timer) lv_timer_del(s->timer); s->timer = 0; app_free(s); }
APP_EXPORT(hello, "Hello", 0, hello_create, hello_back, hello_destroy)
