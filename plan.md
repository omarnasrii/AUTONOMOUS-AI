# Portability Plan

Goal: run on any Linux distribution and desktop, not only KDE on Wayland.
Stages 1 and 2 only. Windows and macOS are out of scope here.

---

## Decision: split the project in two

The toolkit has two halves with different portability profiles.

| Part | Nature | Portable today |
|---|---|---|
| **Report pipeline** | Markdown to PDF and DOCX, templates, figure housekeeping | Almost. Pure Python plus cross-platform binaries. |
| **GUI automation** | Screenshots, pointer, keyboard, window discovery | No. Tied to KDE, Wayland, ydotool, AT-SPI. |

Keep **one distribution** (`autonomous-ia`). Split into two subpackages, and
make the automation dependencies optional.

Rejected: two separate distributions. It doubles versioning and publishing for
no gain at this size. Revisit only if the halves start releasing on different
schedules.

### How the two halves connect

The seam is one executable, not an import:

- `build-report` runs `capture.sh` as an opaque program. It never calls a
  screenshot or pointer backend.
- `capture.sh` is what calls `autonomous-shot`, `code2img`, or anything else
  that writes into `figures/`.

So the workflow stays one piece: new-report, edit, shot, build. The code split
only keeps GUI imports out of the report path. That makes the report half
testable and portable with no display.

### Dependency split

Automation ships in the default install. It is the point of the toolkit, so it
must not sit behind an extra. Pillow stays core because cropping needs it.

```toml
dependencies = ["markdown>=3.5", "weasyprint>=60", "pyyaml>=6", "pillow>=10"]

[project.optional-dependencies]
a11y = ["dogtail>=2.0"]        # Linux AT-SPI window discovery
portal = ["dbus-next>=0.2"]    # freedesktop screenshot portal
dev = ["pytest>=8", "ruff>=0.5", "mkdocs>=1.5", "mkdocs-material>=9",
       "mkdocstrings[python]>=0.24", "zensical>=0.1"]
```

NumPy is dropped. The Pillow path gives the same result as the NumPy array math
at the current threshold. It is about 4x faster and allocates no large arrays:
at 4K, 314 ms and 216 MB peak become 78 ms and ~0 MB.

Extras cover only what needs an extra system package, or is niche. The console
script names stay the same, and the `scripts/` wrappers keep working.

---

## Proposed file structure

```
src/autonomous_ia/
├── __init__.py
├── cli.py                     # all console entry points
├── config.py                  # + platformdirs
├── process.py
├── report/                    # Part A - portable, no GUI
│   ├── __init__.py
│   ├── pdf.py                 # was report.py
│   ├── template.py            # was new_report.py
│   ├── build.py               # was build_report.py
│   └── templates/report.md    # package data
└── automation/                # Part B - platform-specific
    ├── __init__.py
    ├── doctor.py              # report detected backends and missing tools
    ├── capture.py             # was screenshot.py
    ├── pointer.py             # was control.py
    ├── a11y.py                # window discovery
    └── backends/
        ├── __init__.py        # selection + config override
        ├── screenshot/
        │   ├── __init__.py
        │   ├── portal.py      # freedesktop portal (needs dbus-next)
        │   ├── kde.py         # spectacle
        │   ├── gnome.py       # gnome-screenshot
        │   ├── wlroots.py     # grim, slurp
        │   ├── x11.py         # mss, import
        │   └── flameshot.py   # interactive region
        └── input/
            ├── __init__.py
            ├── ydotool.py
            ├── wtype.py
            ├── xdotool.py
            └── pynput.py      # Linux X11 now, Windows/macOS later
```

---

## Interfaces

Three small contracts. Every backend implements one; nothing above them
mentions a tool by name.

```python
# backends/screenshot
def available() -> bool
def capture_full(output: Path) -> None
def capture_region(output: Path) -> None   # interactive selection

# backends/input
def available() -> bool
def move_relative(dx: int, dy: int) -> None
def move_absolute(x: int, y: int) -> None  # raise Unsupported if the tool cannot
def click(button: int = 1) -> None
def type_text(text: str) -> None
def pointer_position() -> tuple[int, int] | None

# a11y
def find_window(app_name: str) -> tuple[int, int, int, int] | None
```

Selection:

```python
select("screenshot")                 # first available in the platform order
select("input", prefer="xdotool")    # explicit override
```

Config gains one optional key:

```yaml
backends:
  screenshot: "grim"     # optional: force one
  input: "ydotool"
```

---

## Backend matrix

| Backend | Session | Full | Region | Input | Notes |
|---|---|---|---|---|---|
| portal | Wayland, X11, any DE | yes | yes | no | Best coverage. Needs `dbus-next` and a portal implementation. |
| grim + slurp | wlroots (Sway, Hyprland) | yes | yes | no | Simple, reliable. |
| spectacle | KDE | yes | yes | no | Current default. `-p` adds the pointer overlay. |
| gnome-screenshot | GNOME | yes | yes | no | Not always installed by default. |
| flameshot | Any X11/XWayland | yes | yes | no | Good interactive selection. |
| mss | X11 | yes | no | no | Pure Python, no binary. |
| import | X11 | yes | yes | no | ImageMagick. |
| ydotool | Linux uinput | no | no | yes | Current default. Needs ydotoold. |
| xdotool | X11 | no | no | yes | Absolute moves and pointer position. |
| wtype | Wayland | no | no | text only | Typing only, no mouse. |
| pynput | X11, Windows, macOS | no | no | yes | Cross-platform later. |

Recommended detection order:

```
screenshot: portal -> grim -> spectacle -> gnome-screenshot -> flameshot -> mss -> import
input:      ydotool -> xdotool -> wtype -> pynput
```

---

## Stage 1 - Linux portability

Target: 3-5 days.

- [ ] Restructure into `report/` and `automation/` subpackages. Keep every
      console entry point name and every `scripts/` wrapper working.
- [ ] Move Pillow into the core dependencies. Add the `a11y` and `portal`
      extras.
- [ ] Add `platformdirs`; replace `~/.config` and `XDG_CONFIG_HOME` handling.
- [ ] Replace `/tmp/opencode/_a.png` and `_b.png` with `tempfile`.
- [ ] Screenshot backends: `grim`, `gnome-screenshot`, `mss`, `import`.
      Keep `spectacle` and `flameshot`. Add `portal` behind the `portal` extra.
- [ ] Input backends: `xdotool`, `wtype`, `pynput`. Keep `ydotool`.
      Add `move_absolute` and `pointer_position` where the tool supports it.
- [ ] Remove the unconditional `QT_QPA_PLATFORM=wayland`. Set it only for the
      `spectacle` call.
- [ ] Rewrite `pointer.goto`: use `pointer_position()` when available, and fall
      back to the screenshot-diff loop only when it is not.
- [ ] `new_report`: `$VISUAL`, then `$EDITOR`, then `config.editor`, then the
      platform opener (`xdg-open`, and later `open` and `start`).
- [ ] `build_report`: accept any executable as `capture.sh`. Do not require
      `os.X_OK` on Windows later; on Linux it is fine for now.
- [ ] `install.sh`: add `zypper`. Print the missing tools instead of failing.
- [ ] Docs: a per-distro package table and the backend matrix.

## Stage 2 - Hardening

Target: 2-3 days.

- [ ] `autonomous doctor`: print the detected backend per capability, the
      missing tools, and the config path. This is the support command.
- [ ] Drop NumPy from `pointer.cursor_pos`. Use `PIL.ImageChops.difference`,
      `ImageChops.add`, `point`, and `getbbox`/`histogram`, all in C. The
      result is identical at the current threshold of 60 (checked over 811
      cases). Keep the threshold below 255, because 8-bit `add` clamps.
- [ ] Unit tests with fake backends: selection order, each backend's command
      construction, the `prefer` override, and the pointer fallback.
- [ ] No test requires a display. GUI paths are skipped, not failed.
- [ ] CI: the test job already installs Pillow. No NumPy once the drop lands.
- [ ] Run the X11 pointer path under `Xvfb` where it is cheap. Keep the rest
      mocked.
- [ ] Docs: how to force a backend, and what `doctor` reports.

---

## Acceptance criteria

1. On a GNOME Wayland session, `autonomous-shot --full` works with no
   KDE tools installed.
2. On X11, `autonomous-shot --full` and `autonomous-control` work through
   `xdotool` and `mss`.
3. No hardcoded `/tmp/...` path, and no unconditional `QT_QPA_PLATFORM`.
4. `autonomous doctor` names the backend in use and the tools that are missing.
5. Every existing test passes unchanged in intent, and no test needs a display.
6. The default install pulls no NumPy. `autonomous-control` works with Pillow
   alone.

---

## Risks

| Risk | Mitigation |
|---|---|
| The portal is not free. The reply arrives as a D-Bus signal, so a plain `gdbus call` is not enough. | Implement the CLI backends first. Add the portal behind the optional extra. |
| The obvious D-Bus client, `dbus-next`, is unmaintained (last release 2021, alpha status). | Keep the portal optional. Decide the client when the backend is built: `jeepney` (maintained) or the system `pydbus`/`python3-gi`. |
| Wayland has no standard pointer position. | Use the tool when it exists (`xdotool`), keep the screenshot-diff fallback otherwise. |
| `mss` cannot capture a native Wayland screen. | Prefer the compositor tools on Wayland; use `mss` for X11 only. |
| Region selection differs per desktop. | Try `flameshot`, `spectacle -r`, `gnome-screenshot -a`, `slurp`. |
| GUI paths cannot run in CI. | Mock by default, `Xvfb` for X11, manual check in VMs. |
| The restructure touches every import. | Keep the public entry points stable and do it in one commit with tests green. |
| `ImageChops.add` clamps at 255, so a threshold of 255 or more cannot work. | The threshold is 60 and stays below 255. Document the bound in the function. |

---

## Out of scope

- Stage 3, Windows: `mss`, `pynput`, `pywinauto`, a PowerShell install, and a
  non-bash capture hook.
- Stage 4, macOS: `screencapture`, Quartz, pyobjc, and the Screen Recording and
  Accessibility permission prompts the user must grant by hand.
- A TUI.

Roughly 4-6 weeks for all three operating systems. Stages 1 and 2 alone give
"any Linux desktop" for about one week.
