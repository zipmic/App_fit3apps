# apps/: your own standalone `.f3x` apps

One folder per app: `apps/<id>/<id>.c`, optionally `apps/<id>/icon.png` (64 x 64 with transparency).

```powershell
python tools\f3x.py new myapp "My App"          # creates apps\myapp\myapp.c from tools\templates\app.c.tmpl
python tools\f3x.py build apps\myapp\myapp.c    # -> build\f3x\myapp.f3x
```

Rules: [../CLAUDE.md](../CLAUDE.md). Reference: [../knowledge/README.md](../knowledge/README.md). The toolkit's own demo apps stay in [../src/watch/apps](../src/watch/apps/README.md).

## The apps here

| App | Folder | What it does | Watch-tested |
|---|---|---|---|
| Color Light | `colorlight/` | full-screen colour light, 16 colours, brightness by dragging | yes |
| Strobe | `strobe/` | flashing light, 1-10 Hz, five colours | no |
| Pop! | `pop/` | one-minute tapping game for small children, adapts to the player | no |
| Pomodoro / Probe | `pomodoro/`, `pomoprobe/` | focus timer; the background-execution probe (knowledge/background.md) | partly |
| Night Light | `nightlight/` | dim bedtime light that fades out over a 5-60 min timer | no |
| Visual Timer | `timetimer/` | countdown as a shrinking disc and a ring of dots | no |
| Toothbrush | `brush/` | 2-minute brushing timer in four parts, stars | no |
| Fireworks | `fireworks/` | bursts of colour where the finger touches | no |
| Simon | `simon/` | colour-sequence memory game, kind mode (no game over) | no |
| Reaction | `reaction/` | reaction time to a green screen, average and best | no |
| 2048 | `g2048/` | the sliding-tile game; swipes kept on the board | no |
| Dice Bag | `dicebag/` | coin, d4-d100, who starts, two teams | no |

Shared code: `_lib/applib.h` (screen kept on, brightness held, random numbers, colour fades) and `_lib/apprig.py` (the emulator test rig). Every app has `test_<id>.py`.
