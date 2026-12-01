# Cisco Packet Tracer

**Type:** Electron-based (likely).
**Best path:** Playwright over CDP.
**Fallback:** ydotool and `control.py`. AT-SPI rarely works.

## Launch with a debug port

```bash
/opt/pt/packettracer --remote-debugging-port=9222
```

If that path does not exist, find the Electron binary first:

```bash
ps aux | grep -i packettracer
```

## Automate (Playwright)

```python
from playwright.async_api import async_playwright

async def automate_packet_tracer():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        page = browser.contexts[0].pages[0]
        await page.click('button:has-text("Router")')
```

Use standard Playwright selectors after you connect.

## Screenshots with validation + auto-fix

```bash
# Capture with OCR validation and auto-fix via Playwright
autonomous-shot --auto packet-tracer topology --validate --cdp-port 9222 --max-retries 3
```

Or via `autonomous-run-tp`:

```json
[
  {"app": "packet-tracer", "action": "open", "file": "/home/user/tp3.pkt", "cdp_port": 9223},
  {"action": "wait", "seconds": 10},
  {"app": "packet-tracer", "action": "capture", "name": "topology", "validate": true, "cdp_port": 9223},
  {"app": "packet-tracer", "action": "click", "selector": "button:has-text('Play')", "cdp_port": 9223},
  {"action": "wait", "seconds": 15},
  {"app": "packet-tracer", "action": "capture", "name": "running", "validate": true, "cdp_port": 9223}
]
```

Auto-fix strategies for Packet Tracer:
- Reconnect device/link on "device not connected", "link down", "interface down"

## If Packet Tracer is not Electron

Fall back to `control.py`. See [Decision Order](decision-order.md).

```bash
autonomous-control 400 300   # move and click
```
