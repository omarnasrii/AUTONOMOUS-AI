# Terminals

**Type:** Qt (Konsole) or GTK (GNOME Terminal).
**Best path:** shell injection with `wtype`, or AT-SPI for menus and buttons.
**Fallback:** ydotool and `control.py`.

## Shell injection

`wtype` sends keystrokes to the focused window. This is the simplest path.

```bash
wtype -M ctrl -k c -m ctrl   # Ctrl+C
wtype "ls -l\n"              # type a command and press Enter
```

## AT-SPI for menus and buttons

```python
from dogtail.tree import root

app = root.application('konsole')
app.child('File').click()
app.menu('New Tab').click()
```

## Capture terminal output as a figure

Render captured text as a terminal-style PNG:

```bash
./scripts/term2img out.txt figures/resultat.png "python3 script.py"
```

Render a source file as a syntax-highlighted PNG:

```bash
./scripts/code2img script.py figures/code.png
```
