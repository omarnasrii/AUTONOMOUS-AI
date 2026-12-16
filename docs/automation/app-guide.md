# App-Specific Automation Guide

Read machine values (ports, database names, container names, paths) from the
cheatsheet (`~/.config/autonomous-ia/cheatsheet.yaml`). Never hardcode them.

## How to Choose a Path

Do not trust the app type in a guide. Test it in this order on the running app:

1. Does it have a D-Bus interface, a CLI, or a script API? Use it.
2. Does it appear in the accessibility tree? Use AT-SPI with a11y on.
3. Does it answer on a CDP port? Use Playwright. (Electron and CEF apps only.)
4. Neither? Use ydotool + `control.py`.

`wtype` does not work on this compositor: no virtual-keyboard protocol. Use
`ydotool` for text and keys.

## Validated Capture

After the app runs, capture with validation so no error image enters the report:

```
Capture the window. Ask the tool to validate the image.
If the app answers on a CDP port, ask it to auto-fix and retake on error.
```

The tool then runs: capture, OCR, fix, retake. It retries up to `--max-retries`.

---

## Cisco Packet Tracer
**Type:** Qt. Not Electron. No CDP endpoint.
**Best path:** an already-open device CLI, or the project file format.
**Fallback:** AT-SPI (frame and toolbars only) -> ydotool.

The canvas exposes no accessible nodes, and the device labels are not legible to
OCR, even upscaled. Do not click the canvas to find a device.

**Console path (proven):**
```python
from autonomous_ia.backends.pixel import focus_window, type_text, press_key

focus_window("packettracer")
type_text("show vlan brief")
press_key("Return")
```

Capture the window, then assert `text_present` for a line the command must
print. Keep the command read-only.

Packet Tracer may run in a distrobox container. Read `container`, `binary`, and
`window_match` from the cheatsheet. It starts a `--progress-bar-server` helper
every few seconds; the adapter prunes them. Close Packet Tracer when idle.

---

## MySQL Workbench
**Type:** GTK in this deployment.
**Best path:** a read-only SQL account, queried through `MySqlConnection`.
**Fallback:** AT-SPI for the GUI, then ydotool.

Reading rows through a client is deterministic. It needs no click and no OCR.

```python
from autonomous_ia.apps.mysql import MySqlConnection, MySqlWorkbench
from autonomous_ia.cheatsheet import get_app_config

conn = MySqlConnection.from_config(get_app_config("mysql-workbench"))
assert conn.probe() is None
rows = conn.query("select count(*) from DEVSOFT.THEME")
MySqlWorkbench(conn).assert_query("show databases", "DEVSOFT")
```

**Prereq (AT-SPI):** `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` (Qt) or
`GTK_MODULES=gail:atk-bridge` (GTK).

Do not assume a CDP port exists. Probe it before you pass `--cdp-port`.

---

## Terminal Apps (Konsole, GNOME Terminal, etc.)
**Type:** Qt/GTK
**Best path:** `ydotool` typing into the focused window, or AT-SPI for menus.
**Typing:**
```python
from autonomous_ia.backends.pixel import type_text, press_key

type_text("ls -l")
press_key("Return")
```
**AT-SPI (for menu/button clicks):**
```python
from dogtail.tree import root
app = root.application('konsole')
app.child('File').click()
app.menu('New Tab').click()
```

---

## Firefox / Chrome / Web Browsers
**Best path:** Playwright (native support)
```python
from playwright.async_api import async_playwright

async def automate_browser():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        page = await browser.new_page()
        await page.goto('https://example.com')
        await page.fill('input[name="q"]', 'search term')
        await page.click('button[type="submit"]')
```

---

## VS Code
**Type:** Electron
**Best path:** Playwright via CDP
```bash
code --remote-debugging-port=9222
```
```python
# Connect and automate
```

---

## LibreOffice
**Type:** Custom (VCL)
**Best path:** UNO API (LibreOffice's own automation)
```python
import uno
localContext = uno.getComponentContext()
resolver = localContext.ServiceManager.createInstanceWithContext(
    "com.sun.star.bridge.UnoUrlResolver", localContext)
ctx = resolver.resolve("uno:socket,host=localhost,port=2002;urp;StarOffice.ComponentContext")
# Use UNO API
```
**Fallback:** ydotool + control.py (no AT-SPI, no CDP)

---

## Generic Qt Apps (Dolphin, Kate, Konsole, etc.)
**Best path:** AT-SPI with `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1`
**Launch:**
```bash
QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 dolphin
```
**Then use dogtail/pyatspi as with MySQL Workbench.**

---

## Generic GTK Apps (Gedit, Nautilus, GIMP, etc.)
**Best path:** AT-SPI (usually works out of the box)
```python
from dogtail.tree import root
app = root.application('gedit')
# ...
```

---

## Summary Table

| App | Type | Primary | Fallback |
|-----|------|---------|----------|
| Packet Tracer | Qt (container) | Open device CLI | ydotool |
| MySQL Workbench | GTK | SQL adapter (read-only user) | AT-SPI, ydotool |
| Terminal | Qt/GTK | ydotool typing / AT-SPI | ydotool |
| Browsers | Native | Playwright (CDP) | — |
| VS Code | Electron | Playwright (CDP) | ydotool |
| LibreOffice | Custom | UNO API | ydotool |
| Qt apps | Qt | AT-SPI (a11y on) | ydotool |
| GTK apps | GTK | AT-SPI | ydotool |

**Capture rule:** after any capture, validate the image. If a CDP port answers,
also auto-fix and retake. Never let an error image reach the report.

---

## Testing Checklist for New Apps

1. **Identify app type:** `ps aux | grep appname`, check `/proc/PID/exe`, `file /path/to/binary`
2. **Try AT-SPI:** Launch with a11y, run `accerciser`, see if tree appears
3. **Try Playwright:** Launch with `--remote-debugging-port`, connect
4. **Try CLI/D-Bus:** `app --help`, `busctl --user list | grep app`
5. **Fallback:** ydotool + control.py (always works, slowest)