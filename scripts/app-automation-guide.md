# App-Specific Automation Guide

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
**Type:** GTK application
**Best path:** AT-SPI (dogtail/pyatspi)
**Prereq:** Launch with accessibility:
```bash
QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 mysql-workbench
# Or for GTK:
GTK_MODULES=gail:atk-bridge mysql-workbench
```
**Discover elements:**
```bash
# Run accerciser, point at MySQL Workbench window
# Or use Python:
python3 -c "
import dogtail.tree
root = dogtail.tree.root
app = root.application('mysql-workbench')
for window in app:
    print(window.roleName, window.name)
    for child in window:
        print('  ', child.roleName, child.name)
"
```
**Automation:**
```python
from dogtail.tree import root

app = root.application('mysql-workbench')
# Navigate: File → New Model
app.menuBar.File.New_Model.click()
# Fill in model name
app.dialog('New Model').child('Model Name').typeText('MyModel')
# ...
```

**Fallback:** If AT-SPI fails, Playwright (if Web-based parts) → ydotool + control.py.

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
| MySQL Workbench | GTK | AT-SPI (dogtail) | ydotool |
| Terminal | Qt/GTK | Shell (wtype) / AT-SPI | ydotool |
| Browsers | Native | Playwright | — |
| VS Code | Electron | Playwright (CDP) | ydotool |
| LibreOffice | Custom | UNO API | ydotool |
| Qt apps | Qt | AT-SPI (a11y on) | ydotool |
| GTK apps | GTK | AT-SPI | ydotool |

---

## Testing Checklist for New Apps

1. **Identify app type:** `ps aux | grep appname`, check `/proc/PID/exe`, `file /path/to/binary`
2. **Try AT-SPI:** Launch with a11y, run `accerciser`, see if tree appears
3. **Try Playwright:** Launch with `--remote-debugging-port`, connect
4. **Try CLI/D-Bus:** `app --help`, `busctl --user list | grep app`
5. **Fallback:** ydotool + control.py (always works, slowest)