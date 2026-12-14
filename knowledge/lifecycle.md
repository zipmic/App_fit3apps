# Application lifecycle

## The contract (src/watch/ui.h, src/watch/apps/README.md) [HW]

```c
#include "ui.h"
typedef struct { /* all state */ lv_timer_t *timer; /* ... */ } MyApp;

static void *my_create(lv_obj_t *root);    /* build the page as children of root; return the state from app_malloc, or 0 to refuse */
static int   my_back(void *st);            /* back gesture: 1 = I used it (closed an overlay), 0 = leave the app */
static void  my_destroy(void *st);         /* stop timers, unsubscribe, save, app_free(st). Do NOT touch widgets */
APP_EXPORT(myapp, "My app", 0, my_create, my_back, my_destroy)
```

With `-DF3X_BUILD` (always, for `.f3x`), `APP_EXPORT` becomes the one global `const App f3x_app = { name, 0, create, back, destroy }`; the icon argument is ignored (the file carries it).

## What the hub does (src/watch/hub.c)

**Open** (default "host" mode, every app a window of its own, id `0x10`):
1. A tap on the row → `wm_open(2, 0x10, 0x100 + slot, 0xf)`; the window manager calls the hub's `host_create`.
2. `inst_load`: open `/user/hub/aNN.f3x`, re-check header and firmware id, `app_malloc(image + relocs)` (must be 8-byte aligned), read, CRC, relocate. Failure → a strong buzz (`motor_once(4,1)`), nothing opens.
3. `root` = **the window's screen itself** (`lv_obj_create(NULL)`, black, not scrollable). The hub stores its own pointer in the screen's `user_data` (`+0x10`) and has an event callback on it.
   **Do not change `root`'s user data, flags or event callbacks**; add children.
4. `state = create(root)`. If it returns 0 the screen shows "Cannot open this app".
5. The manager slides the window in (stock push animation).

**Back gesture** (direction 2 on the screen): `back(state)`; if it returns 0, `wm_open(3, -1, 0, 0x14)` slides the window out; then `ui_gesture_consume()`.

**Close**: the manager deletes the screen → LVGL deletes **all children first**, then sends `LV_EVENT_DELETE` to the screen → the hub calls `destroy(state)` → frees the code block.
So in `destroy` your widgets are **already gone**: never call LVGL on them; just delete timers, unsubscribe callbacks, flush your file, `app_free(state)`.
In the fallback mode (`--no-native-transitions`, app in a container of the hub) the hub deletes the container, then calls `destroy`: same rule.

**Also closes the app**: the side key's short press (watch face), the double press, a notification taking over, the window being deleted for any reason. `destroy` is the only hook you get;
make it complete and idempotent-safe (check pointers, zero them).

## Window manager rules (hub-only, for completeness)

The window event function is asked questions and its return value is used: query 8 = key policy (answer `0x2c4`), queries 6/7/9 = 0. Garbage answers give a dead side key and a reversed animation.
Arguments arrive unmasked: use the low byte. Kinds: 0 entered, 1 left, 2/3 LCD off/on. Apps never see any of this [HW].

## Checklist per app

- [ ] `create`: `app_malloc` + check 0 + `fill8(s, 0, sizeof *s)`; load the saved blob and validate it; build widgets; create timers last; return `s`.
- [ ] Every event callback starts with `if (lv_event_get_code(e) != EV_CLICKED) return;` (or the code it wants).
- [ ] `back`: close the topmost overlay and return 1, else return 0.
- [ ] `destroy`: `lv_timer_del` each timer; unsubscribe sensors; restore screen-off/brightness if changed; flush the save; `app_free(s)`. No LVGL calls.
- [ ] No callback (timer, sensor, event) can run after `destroy`: anything registered outside the widget tree must be removed there.
- [ ] Works after reopen (state restored from file), after a reboot (no RAM assumptions), and with the vibration setting off.
