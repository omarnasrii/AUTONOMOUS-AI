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

## Automate

```python
from playwright.async_api import async_playwright

async def automate_packet_tracer():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        page = browser.contexts[0].pages[0]
        await page.click('button:has-text("Router")')
```

Use standard Playwright selectors after you connect.

## If Packet Tracer is not Electron

Fall back to `control.py`. See [Decision Order](decision-order.md).

```bash
autonomous-control 400 300   # move and click
```
