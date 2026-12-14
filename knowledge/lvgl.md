# LVGL in the firmware

The firmware contains **LVGL 8.3.x** (minor version unknown), compiled with `LV_USE_LARGE_COORD` (32-bit coordinates): `lv_obj_t` is 44 bytes, the flags word is at `+0x24`, `lv_area_t` is 16 bytes,
`LV_EVENT_DELETE` is 33 [EMU, DISASM; toolkit docs/details.md §1]. Its `lv_conf.h` is **not known**. Consequences:

- Only functions with an address in [functions.csv](functions.csv) exist for us. A function in the LVGL docs but not in the table may be absent, inlined, or simply not found yet: **do not call it.**
- Never link LVGL (or any library) into an app. Call the firmware's copy through `ui.h`-style macros: `#define name(args) F(0xADDR, ret, (types))(args)`.
- Structs whose layout depends on `lv_conf.h` (e.g. `lv_anim_t`, `lv_style_t`, `lv_draw_*_dsc_t`) are risky to allocate yourself. The toolkit avoids them; so should you, unless the emulator proves the layout.

## What apps can use today

**HW** = wrapped in `src/watch/ui.h` and used by the toolkit's apps or hub on a real watch.

| Need | Function (ui.h macro) | Tier |
|---|---|---|
| plain object / container / card | `lv_obj_create` (`mk_box` sets size, pos, colour, radius, no padding, not scrollable) | HW |
| text | `lv_label_create`, `lv_label_set_text` (`mk_text`, `set_txt` caches the text and only redraws on change) | HW |
| image | `lv_img_create`, `lv_img_set_src` (an `lv_img_dsc_t`, e.g. the 4-bit indexed `Icon` of ui.h) | HW |
| button | `mk_pill`: an `lv_obj` + label + `lv_obj_add_event_cb` (no `lv_btn` needed) | HW |
| position / size | `lv_obj_set_pos`, `lv_obj_set_size`, `lv_obj_set_width`, `lv_obj_align_to`, `lv_obj_update_layout` | HW |
| flags | `lv_obj_add_flag`, `lv_obj_clear_flag` (`FL_HIDDEN`, `FL_CLICKABLE`, `FL_SCROLLABLE`) | HW |
| delete | `lv_obj_del`, `lv_obj_clean` (children) | HW (caution: never inside the object's own event callback for that object, never in `destroy`) |
| scrolling | `lv_obj_set_scrollbar_mode(o, 0)`, `lv_obj_scroll_to_y` | HW |
| events | `lv_obj_add_event_cb(o, cb, 0 /*ALL*/, user)`, `lv_event_get_code/target/user_data` | HW |
| style (local, selector 0) | `set_bg_color`, `set_bg_opa`, `set_border_width`, `set_radius`, `set_text_color`, `set_text_font`, `set_text_align`, `set_pad_all` | HW |
| timers | `lv_timer_create`, `lv_timer_del`, `timer_user_data` (user data at `timer + 12`) | HW |
| time | `lv_tick_get` (ms) | HW |
| gestures | `lv_indev_get_act`, `lv_indev_get_gesture_dir` | HW (hub; apps get the back gesture through `back()`) |

Other functions present in the firmware (tier DISASM or EMU unless noted; check the row before use):

- **Objects:** `lv_obj_set_x/y/height`, `lv_obj_set_align`, `lv_obj_align` (two variants: RTL-aware `0x2c277c4c` and plain `0x2c277c80`), `lv_obj_get_width/height/coords/parent/screen/child/child_cnt/index`,
  `lv_obj_invalidate` (`0x2c2782a8`, used by the fork's benchmark on a watch: HW-3P), `lv_obj_set_flex_flow/align`, `lv_obj_set_scroll_dir/snap_x`, `lv_obj_scroll_by/to_x/to`, `lv_obj_get_scroll_x/y`.
- **Events:** `lv_event_send` (EMU: the tests click through it), `lv_event_get_current_target`, `lv_event_get_param`.
- **Widgets** (class address = the widget exists):

| Widget | Create | Other functions | Tier |
|---|---|---|---|
| label | `0x2c28de90` | `set_text`, `set_text_fmt` (varargs, likely), `set_long_mode` (likely), `get_text` | HW / DISASM |
| img | `0x2c2905ac` | `set_src`, `set_angle`, `set_pivot`, `set_zoom` (256 = 1x; 384 used on a watch by the fork: HW-3P), `set_antialias`, `set_size_mode`, `get_src` | HW / DISASM |
| btn | `0x2c290474` | — (theme-styled; the toolkit uses plain objects) | DISASM |
| bar | `0x2c296220` | `set_range`, `set_value`, `set_mode` (verified) | DISASM |
| slider | `0x2c28f984` | none located | DISASM (likely) |
| roller | `0x2c28fda0` | none located | DISASM (likely) |
| line | `0x2c296654` | none located (`set_points` unknown) | DISASM (likely) |
| checkbox | `0x2c295ba8` | none located | DISASM (likely) |
| dropdown | `0x2c291368` | none located | DISASM (likely) |
| chart | `0x2c272188` | none located | DISASM (likely) |
| switch | class only `0x2c388a54` | stock pages draw switches as **images** (IDs 1276/1278) | DISASM |

  **Not located** (assume absent): arc, canvas, textarea, btnmatrix, table, keyboard, and all `extra/` widgets (calendar, colorwheel, imgbtn, led, list, menu, meter, msgbox, span, spinbox, spinner, tabview, tileview, win).
  For pixel graphics use an `lv_img` over your own buffer and `lv_obj_invalidate` (the fork's Game Boy emulator and benchmark do this; HW-3P).
- **Styles:** `lv_style_init`, `lv_style_set_prop`, ~45 `lv_style_set_*`, `lv_obj_add_style` (verified), `lv_obj_remove_style`, and ~60 `lv_obj_set_style_*` local setters (verified; the toolkit wraps eight).
  Local setters take `(obj, value, selector)`; the ui.h macros pass selector 0 = `LV_PART_MAIN | LV_STATE_DEFAULT`. `lv_style_t` is caller-allocated (8 bytes in 8.3, more with `LV_USE_ASSERT_STYLE`): allocate 16 in your state if you use it.
- **Animation:** `lv_anim_init`, `lv_anim_start`, `lv_anim_del`, `lv_anim_get`, `lv_anim_path_linear`, `lv_anim_speed_to_time`. `lv_anim_t`'s layout depends on `lv_conf.h`: **untested for apps; prefer an `lv_timer`.**
- **Memory:** `lv_mem_alloc/free/realloc` (the LVGL heap, separate from `app_malloc`), `lv_memset_00`, `lv_memcpy`.
- **Display:** `lv_disp_get_default`, `lv_disp_get_hor_res/ver_res/dpi`, `lv_disp_get_layer_top/sys`, `lv_scr_load` (**hub-only**: the window manager owns screens).
- **Fonts / images / FS:** `lv_font_load` (do not load your own fonts: use the tables below), `lv_fs_open/read/seek/close`, `lv_img_decoder_*`.

## Enums (LVGL 8.3, consistent with the firmware where checked)

- **Events:** 0 ALL, 1 PRESSED, 2 PRESSING, 3 PRESS_LOST, 4 SHORT_CLICKED, 5 LONG_PRESSED, 6 LONG_PRESSED_REPEAT, **7 CLICKED**, 8 RELEASED, 9 SCROLL_BEGIN, 10 SCROLL_END, 11 SCROLL, **12 GESTURE**, 13 KEY,
  14 FOCUSED, 15 DEFOCUSED, 16 LEAVE, 17 HIT_TEST, 18 COVER_CHECK, 19 REFR_EXT_DRAW_SIZE, 20 DRAW_MAIN_BEGIN, 21 DRAW_MAIN, **22 DRAW_MAIN_END** (used by the fork's benchmark to count frames), 23 DRAW_POST_BEGIN,
  24 DRAW_POST, 25 DRAW_POST_END, 26 DRAW_PART_BEGIN, 27 DRAW_PART_END, 28 VALUE_CHANGED, 29 INSERT, 30 REFRESH, 31 READY, 32 CANCEL, **33 DELETE** (EMU-checked), 34 CHILD_CHANGED, 35 CHILD_CREATED, 36 CHILD_DELETED,
  37–40 SCREEN_*, 41 SIZE_CHANGED, 42 STYLE_CHANGED, 43 LAYOUT_CHANGED, 44 GET_SELF_SIZE. The toolkit has used 1, 5, 7, 12, 33 on a watch.
- **Object flags** (bit): 0 HIDDEN, 1 CLICKABLE, 2 CLICK_FOCUSABLE, 3 CHECKABLE, 4 SCROLLABLE, 5 SCROLL_ELASTIC, 6 SCROLL_MOMENTUM, 7 SCROLL_ONE, 8/9 SCROLL_CHAIN_HOR/VER, 10 SCROLL_ON_FOCUS,
  11 SCROLL_WITH_ARROW, 12 SNAPPABLE, 13 PRESS_LOCK, **14 EVENT_BUBBLE**, 15 GESTURE_BUBBLE, 16 ADV_HITTEST, 17 IGNORE_LAYOUT, 18 FLOATING, 19 OVERFLOW_VISIBLE, 23–30 user/layout/widget flags.
- **States:** DEFAULT 0, CHECKED 1, FOCUSED 2, FOCUS_KEY 4, EDITED 8, HOVERED 0x10, PRESSED 0x20, SCROLLED 0x40, DISABLED 0x80. Parts: MAIN 0, SCROLLBAR 0x10000, INDICATOR 0x20000, KNOB 0x30000, SELECTED 0x40000, ITEMS 0x50000.
  Selector = part | state.
- **Align** (`lv_obj_align_to`): 0 DEFAULT, 1 TOP_LEFT, 2 TOP_MID, 3 TOP_RIGHT, 4 BOTTOM_LEFT, 5 BOTTOM_MID, 6 BOTTOM_RIGHT, 7 LEFT_MID, 8 RIGHT_MID, 9 CENTER, 10–21 OUT_* (20 = `ALIGN_OUT_RIGHT_MID` 0x14 in ui.h).
- **Text align:** 0 AUTO (left for LTR; ui.h calls it `ALIGN_LEFT`), 1 LEFT, 2 CENTER, 3 RIGHT. **Label long mode:** 0 WRAP (default), 1 DOT, 2 SCROLL, 3 SCROLL_CIRCULAR, 4 CLIP.
- **Gesture direction** (`lv_indev_get_gesture_dir`): 1 left, **2 right = back**, 4 top, 8 bottom.

## Look and feel (toolkit docs/details.md §6, HW)

Screen 256 x 402, RGB565. Stock content is 254 px wide (1 px margin). Colours: screen `0x0000`, card `0x2124`, divider `0x4a49`, primary pill `0x5ade`, secondary text `0xadd8`, warning `0xc986`.
Cards: radius 26. Pills: 52 px high in ui.h (`mk_pill`), radius 100; the stock pill is 216 x 60 at BOTTOM_MID. Two half-width pills at y 344 (x 6 and 132, width 118) is the toolkit's footer pattern.

## Fonts

Loaded once at boot by the firmware; read them from RAM tables, never load your own [HW]:

| Table | Address | Sizes by index |
|---|---|---|
| Roboto Medium (`ROBOTO_MEDIUM(i)` in ui.h) | `0x2010b0e0` | 0:86 1:48 2:44 3:40 4:36 5:32 6:30 7:28 8:24 9:23 10:20 |
| Roboto | `0x2010b130` | 86, 50, 48, 40, 36, 34, 32, 30, 28, 26, 24, 22, 20 |
| Roboto Bold 60 | `0x2010b090` | one font |
| LED digital 32 | `0x2010b088` | one font |

ui.h names: `FT_HUGE` (86, **only digits and `:-/`**: any other character dereferences an uninitialised glyph pointer), `FT_POINT` 44, `FT_GAMES` 36, `FT_NAME` 32, `FT_BTN` 28, `FT_SMALL` 24.
The watch-face fonts are **ASCII only**, and some ASCII is missing: Workbench reports no `=` or `|` in the small font, the fork no `~`. Test every string in the emulator or on the watch.
The settings pages use other fonts embedded in the language pack (`text_id_get_font`, `font_by_id`); they cover only the UI strings of that language.

## Practical rules

- Make cards non-scrollable (`mk_box` does); a scrollable child steals vertical swipes.
- Labels are not clickable: a tap on a label inside a clickable card reaches the card. Compare `lv_event_get_target(e)` with your stored objects (the pattern in every toolkit app).
- Change label text only when it changes (`set_txt`): every `lv_label_set_text` re-measures and invalidates.
- Rounded cards with filled children render wrongly **in the emulator only** (black or missing); judge those on the watch.
