# apps/: your own standalone `.f3x` apps

One folder per app: `apps/<id>/<id>.c`, optionally `apps/<id>/icon.png` (64 x 64 with transparency).

```powershell
python tools\f3x.py new myapp "My App"          # creates apps\myapp\myapp.c from tools\templates\app.c.tmpl
python tools\f3x.py build apps\myapp\myapp.c    # -> build\f3x\myapp.f3x
```

Rules: [../CLAUDE.md](../CLAUDE.md). Reference: [../knowledge/README.md](../knowledge/README.md). The toolkit's own demo apps stay in [../src/watch/apps](../src/watch/apps/README.md).
