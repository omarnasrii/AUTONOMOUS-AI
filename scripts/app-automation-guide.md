# App-Specific Automation Guide

Read machine values (ports, database names, container names, paths) from the
cheatsheet (`~/.config/autonomous-ia/cheatsheet.yaml`). Never hardcode them.

## How to Choose a Path

Do not trust the app type in a guide. Test it in this order on the running app:

1. Does it answer on a CDP port? Use Playwright. (Best for Electron apps.)
2. Does it appear in the accessibility tree? Use AT-SPI with a11y on.
3. Neither? Use ydotool + `control.py`.

Many apps support both. Prefer CDP when a debug port answers, because it also
lets the capture validate and auto-fix.

## Validated Capture

After the app runs, capture with validation so no error image enters the report:

```
Capture the window. Ask the tool to validate the image.
If the app answers on a CDP port, ask it to auto-fix and retake on error.
```

The tool then runs: capture, OCR, fix, retake. It retries up to `--max-retries`.

---

## Cisco Packet Tracer
**Type:** Electron-based (likely)
**Best path:** Playwright via CDP
**Setup:**
```bash
# Launch with debug port
/opt/pt/packettracer --remote-debugging-port=9222
# Or find the Electron binary and launch:
# /usr/lib/packettracer/packettracer --remote-debugging-port=9222
```
**Automation:**
```python
from playwright.async_api import async_playwright

async def automate_packet_tracer():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        page = browser.contexts[0].pages[0]  # or find correct page
        # Now use standard Playwright selectors
        await page.click('button:has-text("Router")')
        # ...
```

**Fallback:** If not Electron, try AT-SPI (unlikely) → ydotool + control.py.

---

## MySQL Workbench
**Type:** GTK in some versions, Electron in others. Test the running app.
**Best path:** AT-SPI first, Playwright via CDP if the app answers on a port.
**Prereq (CDP):** Launch with debug port:
```bash
mysql-workbench --remote-debugging-port=9222
```
**Prereq (AT-SPI):** `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` (Qt) or
`GTK_MODULES=gail:atk-bridge` (GTK).
**Automation:**
```python
from playwright.async_api import async_playwright

async def automate():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        page = browser.contexts[0].pages[0]
        
        # Open connection to get query editor
        conn = await page.query_selector('div.connectionTile[role="button"]')
        await conn.click()
        await asyncio.sleep(3)
        
        # Focus editor (Monaco Editor)
        editor = await page.query_selector('.monaco-editor')
        await editor.click()
        
        # Paste and Execute All
        await page.keyboard.press('Control+a')
        await page.keyboard.type(your_sql_script)
        
        exec_all = await page.query_selector('[role="button"]:has-text("Execute All")')
        if exec_all:
            await exec_all.click()
        
        await asyncio.sleep(10)
        await page.screenshot(path="figures/result.png", full_page=True)
        await browser.close()
```

**Fallback:** AT-SPI (limited support) → ydotool + control.py.

---

## Terminal Apps (Konsole, GNOME Terminal, etc.)
**Type:** Qt/GTK
**Best path:** AT-SPI (with a11y on) OR direct shell injection
**Shell injection (simplest):**
```bash
# Send keystrokes to active terminal
wtype -M ctrl -k c -m ctrl  # Ctrl+C
wtype "command\n"           # Type command + Enter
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
| Packet Tracer | Electron | Playwright (CDP) | ydotool |
| MySQL Workbench | GTK or Electron | CDP if a port answers, else AT-SPI | ydotool |
| Terminal | Qt/GTK | Shell (wtype) / AT-SPI | ydotool |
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