# Cisco Packet Tracer

**Type:** Qt application. It is not an Electron app.
**Best path:** the internal JavaScript API or the project file format.
**Fallback:** the accessibility tree, then pixel control.

Packet Tracer has no CDP endpoint. Do not pass `--remote-debugging-port` and do
not set `cdp_port`.

## Deployment in a container

Packet Tracer may run inside a distrobox container. The container name, the
binary path, and the window class come from the cheatsheet, never from the
repository.

```yaml
# ~/.config/autonomous-ia/cheatsheet.yaml
packet-tracer:
  launcher: distrobox
  container: <container>
  binary: <path inside the container>
  window_match: PacketTracer
```

The wrapper in the container sets `QT_QPA_PLATFORM=xcb`, so the window is an
XWayland window. A host screenshot works after a crop to the window geometry.

## Launch

```bash
distrobox-enter -n <container> -- \
  env QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 <binary> ~/tp3.pkt
```

The AppImage manager prints "already active" when an instance runs. Find that
window, focus it, and reuse it. Do not start a second instance.

## Accessibility

Pass `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1` inside the container. Some hosts set
`NO_AT_BRIDGE=1`, which hides Qt widgets from the accessibility tree. Probe the
tree before you rely on it. If the probe returns nothing, use the pixel path
and record the reason.

## Console path (proven)

The canvas has no accessibility nodes, and the device labels are not legible to
OCR, even at 3x. Do not click the canvas to find a device.

Use an already-open device CLI:

1. The user opens the device window and selects the **CLI** tab.
2. Focus the Packet Tracer window.
3. Type the command into the focused console and press Enter.
4. Capture the window and check the text.

```python
from autonomous_ia.backends.pixel import focus_window, type_text, press_key

focus_window("packettracer")
type_text("show vlan brief")
press_key("Return")
```

Then assert `text_present` for a line that the command must print. Keep the
command read-only, such as `show vlan brief` or `show ip interface brief`.

## Capture

```bash
autonomous-shot --auto PacketTracer topology --validate --force
```

Validation reads the image text. An error dialog, a blank frame, or a frame
that is too small stops the capture. Use `--best-effort` only outside a report.

## Close

1. Close the window.
2. Run `distrobox-enter -n <container> -- pkill -f PacketTracer`.
3. Stop the host launcher process group.
4. Check that no process remains.

## Helper processes

Packet Tracer starts a `--progress-bar-server` helper every few seconds in this
deployment. The helpers do not stop on their own. They pile up, and the Qt
processes then crash under memory pressure.

The adapter prunes them after a run:

```bash
distrobox-enter -n <container> -- pkill -f 'progress-bar[-]server'
```

The bracket keeps the command from matching its own process line. Close Packet
Tracer when you do not use it.

## Agents

`autonomous-run-tp` opens Packet Tracer only through the launcher above. Do not
call `packet-tracer` on the host. Read the paths from the cheatsheet.

For a deterministic task, prefer the APIs below over a click:

- Load a `.pkt` file and read the device list.
- Run a `show` command in an open CLI and compare its output.
- Type into the focused console. Never click the canvas.
- Use the internal JavaScript API when the app exposes it.

See [Decision Order](decision-order.md) for the general order.
