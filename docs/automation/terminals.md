# Terminals

**Type:** Qt (Konsole) or GTK (GNOME Terminal).
**Best path:** `ydotool` typing into the focused window, or AT-SPI for menus and
buttons.
**Fallback:** `control.py` for the pointer.

`wtype` is the usual Wayland text tool, but it fails on this desktop:
`Compositor does not support the virtual keyboard protocol`. Use `ydotool`.

## Typing into the focused window

```python
from autonomous_ia.backends.pixel import type_text, press_key

type_text("ls -l")
press_key("Return")
```

From a shell:

```bash
ydotool type "ls -l"
ydotool key 28                # Enter
ydotool key 29:1 46:0         # Ctrl+C (down:up)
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
