# Decision Order

Try the tools in this order. Stop at the first tool that works.

```
1. D-Bus / CLI / App API          native, fastest, stable
2. AT-SPI (dogtail / pyatspi)     GTK and Qt apps (accessibility on)
3. Playwright (CDP)               web and Electron apps
4. ydotool + control.py (pixel)   fallback, slowest
```

## 1. D-Bus, CLI, or app API

Use this path when the app has a D-Bus interface, CLI arguments, or a script
API.

- KWin scripts control windows.
- `qdbus` and `gdbus` call D-Bus methods.
- Many apps have their own CLI.

Check with `busctl --user list`, `gdbus introspect`, or `app --help`.

## 2. AT-SPI (accessibility)

Use this path for GTK and Qt apps that expose an accessibility tree.

Prerequisite for Qt apps:

```bash
export QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1
```

Tools:

- `dogtail` — higher level. `from dogtail.tree import root`
- `pyatspi` — lower level. `pyatspi.Registry.getDesktop(0)`

Discover elements with the `accerciser` GUI.

## 3. Playwright (web and Electron)

Use this path for a browser page or an Electron app with a debug port.

```bash
electron --remote-debugging-port=9222
```

```python
browser = playwright.chromium.connect_over_cdp("http://localhost:9222")
```

## 4. ydotool and control.py (pixel fallback)

Use this path when the app has no accessibility tree and no CDP port.

Prerequisite: `ydotoold` runs (`systemctl --user is-active ydotool`).

Limits:

- No absolute mouse. `control.goto` parks the pointer, then moves once.
- A left click is `0xC0`, not `0x00`.
- Cursor detection is wrong on this compositor. Check a click by its effect.
- `wtype` does not work here. Use `ydotool` for text and keys.

```python
from autonomous_ia import control
control.goto(45, 325)   # absolute coordinates, in one move
control.click()         # left click
control.move(10, 0)     # relative move
```

See [control](../scripts/control.md) for the details.

## Known problems

| Problem | Fix |
|---|---|
| Qt app absent from AT-SPI | Set `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` before you start the app. |
| ydotool click does nothing | Use `0xC0`, not `0x00`. |
| ydotool ignores an absolute move | Use `control.goto()`. It parks the pointer, then moves once. |
| A click lands on the wrong target | Cursor detection misreads this screen. Check the effect of the click, not the pointer. The pixel backend refuses a click when the window moved since the last observation. |
| `wtype` prints "Compositor does not support the virtual keyboard protocol" | Use `ydotool` for text and keys. |
| wkhtmltopdf has no page numbers | Use WeasyPrint. It is the default in `md2pdf`. |
| Packet Tracer absent from AT-SPI | Type into an already-open device CLI. The canvas has no nodes and no CDP. |
| The window position moves | Maximize the window first, or find the window again before each click. |

`TOOLKIT.md` in the repository holds the full reference.
