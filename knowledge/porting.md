# Existing apps worth porting

A port = **rewrite in freestanding C against ui.h** (no libc, no floats, no globals, ≤ 32 KB image). Respect licences: GPL code (InfiniTime) must not be copied into this Apache-2.0 repository;
repositories without a licence (Musicalista store/freemyfit3, fit3-flasher, Fit3Free) give ideas only; MIT/Apache code may be adapted with its notice.

## Fit for the current toolkit (no undocumented APIs)

| Idea | Seen in | Licence of the source | Needs |
|---|---|---|---|
| Stopwatch / lap timer | BangleApps `stopwatch`, `chrono`; InfiniTime `StopWatch` | MIT / GPL | `lv_tick_get`, timer; wall clock not needed |
| Countdown / interval / HIIT / Pomodoro | BangleApps `countdowntimer`, `intervalTimer`, `intervals`; Workbench *Sets timer*; store `timer` | MIT / Apache / none | `motor_once(4)` at the end; keep-screen-on helps (caution) |
| Tally / multi-counter | BangleApps `tally`, `counter2`; toolkit Counter | MIT / Apache | save blob |
| Score keepers (tennis, golf, table games) | toolkit Tennis; BangleApps `tennisscores`, `golfscore`, `score` | Apache / MIT | — |
| Metronome | BangleApps `metronome`; InfiniTime `Metronome` | MIT / GPL | 100 ms-class timer; vibration latency untested |
| Breathing guide | BangleApps `breath`; store `respirar` | MIT / none | timer-driven resize of a box |
| Dice, coin, random pickers | toolkit Dice; BangleApps `diceroll`; store `sorteio` | Apache / MIT / none | xorshift seeded by `lv_tick_get` |
| Calculator | BangleApps `calculator`; InfiniTime `Calculator` | MIT / GPL | integer or fixed-point maths only |
| Morse trainer | BangleApps `morse` | MIT | — |
| To-do / checklist (data sent as a file) | BangleApps `todolist`; Workbench To-do | MIT / Apache | file written by the PC (`f3x_install`-style write to `/user/...`) or phone |
| Small games: 2048, snake, tetris, pong, flappy, sudoku, minesweeper, memory, Simon | BangleApps `game1024`, `snake`, `tetris`, `pong`, `flappy`, `sudoku`; store `g2048`, `snake`, `tetris`, `pong`, `flappy`, `sudoku`, `campomin`, `memoria`, `simon`; InfiniTime `Twos`, `Paddle` | MIT / none / GPL | boxes or an `lv_img` framebuffer; ~30 fps is realistic (rendering numbers in timers-rendering.md) |
| Board-game helpers | toolkit Mars Production | Apache | rows of round buttons |
| QR code display | BangleApps `qrcode` | MIT | encoder in integer C; a 1-bit `lv_img` |
| Flashlight (white screen) | BangleApps `torch`; InfiniTime `FlashLight`; store `lanterna` | MIT / GPL / none | full white box; real max brightness needs the brightness API (caution) |

## Need undocumented APIs (see undocumented.md first)

| Idea | Seen in | Needs |
|---|---|---|
| Spirit level / inclinometer | Workbench *Level* (Apache) | accelerometer subscription (HW-3P) |
| Live heart-rate display, HR zones | BangleApps `hrm`; InfiniTime `HeartRate`; issue #2 | sensor type 6 (HW-3P) |
| Step goals / pedometer views | InfiniTime `Steps`; Workbench step probe | step record (DISASM-3P) |
| Analog/digital clock apps, alarms | many | the RTC (unverified) |
| Remote camera | Workbench *Photo*; stock Camera Remote | camera protocol (DISASM-3P) |
| Phone-driven apps (home controls, to-do sync) | Workbench *Home controls*, *To-do* | `send_reply_frame` + a phone app of your own (HW-3P) |
| Game Boy emulator | Musicalista fork branch (Peanut-GB, MIT) | ROM file in `/user`, large heap, `lv_img` framebuffer at 1.5x zoom; the fork tested it in the emulator (14/14), a watch run is not reported; its image may exceed 32 KB |
| Music to earphones | Workbench *Music* | far outside a plain `.f3x` |

Not portable: anything that needs GPS (the watch has none; Workbench's Map gets positions from the phone), Wi-Fi, a speaker or microphone (no known API).
