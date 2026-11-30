# Portability Plan

Goal: run on any Linux distribution and desktop, not only KDE on Wayland.
Stages 0 through 6. Windows and macOS are out of scope.

---

## Decision: split the project in two (kept)

The toolkit has two halves with different portability profiles.

| Part | Nature | Portable today |
|---|---|---|
| **Report pipeline** | Markdown to PDF and DOCX, templates, figure housekeeping | Almost. Pure Python plus cross-platform binaries. |
| **GUI automation** | Screenshots, pointer, keyboard, window discovery | No. Tied to KDE, Wayland, ydotool, AT-SPI. |

Keep **one distribution** (`autonomous-ia`). Create `automation/` subpackage.
The workflow couples them through `capture.sh`; the code seam is one executable, not an import.

### Dependency block

```toml
dependencies = ["markdown>=3.5", "weasyprint>=60", "pyyaml>=6", "pillow>=10"]

[project.optional-dependencies]
a11y = ["dogtail>=2.0"]        # Linux AT-SPI window discovery
web = ["playwright>=1.40"]     # Electron/web via CDP
dev = ["pytest>=8", "ruff>=0.5", "mkdocs>=1.5", "mkdocs-material>=9",
       "mkdocstrings[python]>=0.24", "zensical>=0.1"]
```

- Pillow is core (cropping needs it). NumPy removed.
- AT-SPI (`pyatspi`) is a system package, not a pip dependency.
- `playwright` is optional and explicit.
- No `portal` extra yet; if built, use `jeepney` (maintained), not `dbus-next`.

---

## Proposed file structure

```
src/autonomous_ia/
├── __init__.py
├── cli.py                     # all console entry points
├── config.py                  # already correct for Linux/XDG
├── process.py                 # raise ToolError, add timeout
├── report/                    # portable, no GUI
│   ├── __init__.py
│   ├── pdf.py                 # was report.py
│   ├── template.py            # was new_report.py
│   ├── build.py               # was build_report.py
│   └── templates/report.md    # package data
└── automation/                # platform-specific
    ├── __init__.py
    ├── errors.py              # ToolError, CaptureError, PointerError, etc.
    ├── session.py             # detect Wayland/X11, compositor, HiDPI
    ├── doctor.py              # report backends + missing tools + JSON
    ├── backends/
    │   ├── __init__.py        # registry + probe/fallover
    │   ├── screenshot.py      # Screenshot interface + backends
    │   ├── pointer.py         # Pointer interface + backends
    │   ├── keyboard.py        # Keyboard interface + backends
    │   └── windows.py         # geometry(app) -> Rect|None
    └── legacy/
        └── control.py         # old cursor_pos diff loop (fallback)
```

---

## Interfaces

```python
# backends/screenshot.py
class Screenshot:
    @staticmethod
    def probe() -> tuple[bool, str]: ...
    def capture(self, out: Path, *, cursor: bool = False, region: Rect | None = None) -> None: ...

# backends/pointer.py
class Pointer:
    @staticmethod
    def probe() -> tuple[bool, str]: ...
    def move_rel(self, dx: int, dy: int) -> None: ...
    def move_abs(self, x: int, y: int) -> None: ...   # raise Unsupported if not available
    def click(self, button: int = 1, count: int = 1) -> None: ...
    def down(self, button: int) -> None: ...
    def up(self, button: int) -> None: ...
    def position(self) -> tuple[int, int] | None: ...

# backends/keyboard.py
class Keyboard:
    @staticmethod
    def probe() -> tuple[bool, str]: ...
    def type_text(self, text: str) -> None: ...
    def key(self, combo: str) -> None: ...

# backends/windows.py
class Windows:
    @staticmethod
    def probe() -> tuple[bool, str]: ...
    def geometry(self, app_name: str) -> Rect | None: ...

# backends/__init__.py
class BackendRegistry:
    def select_screenshot(self, prefer: str | None = None) -> Screenshot: ...
    def select_pointer(self, prefer: str | None = None) -> Pointer: ...
    ...
```

Selection:
```python
registry = BackendRegistry()
screenshot = registry.select_screenshot()      # first probe() that succeeds
pointer = registry.select_pointer(prefer="xdotool")  # explicit override
```

Config gains optional keys:
```yaml
backends:
  screenshot: "grim"     # optional: force one
  pointer: "ydotool"
```

---

## Backend matrix

| Backend | Session | Full | Region | Cursor | Notes |
|---|---|---|---|---|---|
| freedesktop portal | Wayland, any DE | yes | yes | no | Async D-Bus. Prompts on unsandboxed callers. Use `jeepney`. |
| grim + slurp | wlroots (sway, Hyprland) | yes | yes | no | Mutter lacks screencopy; gate on compositor. |
| spectacle | KDE | yes | yes | yes | On non-KDE Wayland routes through portal and prompts. |
| gnome-screenshot | GNOME | yes | yes | yes | Newer GNOME restricts D-Bus API; portal is the fallback there. |
| flameshot | any X11/XWayland | yes | yes | no | Interactive only. Needs portal on Wayland. |
| Pillow ImageGrab | X11 | yes | no | no | Pure Python, uses XCB. Under XWayland: partial or black. Guard on session. |
| ydotool | Linux uinput | no | no | no | Needs `ydotoold` + `/dev/uinput`. Probe daemon + uinput access. |
| xdotool | X11 | no | no | no | On Wayland only affects XWayland clients. Gate on session. |
| wtype | Wayland | no | no | no | Typing only. Needs `zwp_virtual_keyboard_v1` (Mutter lacks). |
| KWin script | KDE/Wayland | no | no | position | Reads `workspace.cursorPos`. |
| hyprctl | wlroots | no | no | position | `hyprctl cursorpos`. |

Proposed detection order (session-keyed):

```
KDE Wayland:    spectacle (full/region/cursor), then portal
wlroots:        grim + slurp (full/region), portal (full)
GNOME Wayland:  gnome-screenshot (full/region/cursor), portal (full)
X11:            Pillow ImageGrab (full), flameshot (region)
Input X11:      xdotool (pointer), xdotool (keyboard)
Input Wayland:  ydotool (pointer), wtype (keyboard on wlroots)
Position KDE:   KWin script
Position wlroots: hyprctl
```

Every backend must implement `probe() -> (ok, reason)` and `capture()` must raise `CaptureError` on a uniformly black image.

---

## Stage 0 — Fix the blocking bugs (1–2 days)

These are prerequisites for everything else.

| Bug | Fix | Test |
|---|---|---|
| **H1** `build_report.dedupe` deletes figures `rapport.md` references | Delete only duplicates whose name is NOT in `rapport.md`, and only when `capture.sh` exists. Warn about the rest. | `test_build_report.py`: referenced duplicate is kept, unreferenced is removed. |
| **H2** `control.main` clicks blindly; ydotool exit codes ignored; `goto` never fails | `goto` raises `PointerError` or returns `(pos, ok)`. `main` exits non-zero without clicking. Use `check=True` on ydotool. | `test_control.py`: failed `goto` must not click; ydotool failure raises. |
| **H3** Title with " : " breaks pandoc; quotes printed in PDF | Write title with `json.dumps(title, ensure_ascii=False)`. Parse front matter with `yaml.safe_load` (pyyaml is core). | `test_report.py`: title "TP n°3 : Réseaux" produces valid PDF and DOCX. |
| **M1** `/tmp/opencode` created at import, world-readable, no cleanup | Use `tempfile.TemporaryDirectory()` inside `cursor_pos()`. Never create at import. | `test_control.py`: temp dir is unique and cleaned. |
| **M12** `process.run` calls `sys.exit`; no timeout; stderr dropped | Raise `ToolError`. Convert to exit in `cli.py`. Add `timeout` parameter. | `test_process.py`: timeout fires; stderr captured; embedding survives. |

---

## Stage 1 — Session, contracts, doctor, fake backends (2–3 days)

| Task | Detail |
|---|---|
| **Session detection** | `session.py`: read `WAYLAND_DISPLAY`, `DISPLAY`, `XDG_CURRENT_DESKTOP`. Return enum { KDE, GNOME, WLROOTS, X11, UNKNOWN }. |
| **Contracts** | Write the 5 interfaces in `backends/` with `probe()` returning `(ok, reason)`. Add `errors.py` with `ToolError`, `CaptureError`, `PointerError`. |
| **Registry** | `backends/__init__.py`: ordered list per capability per session. `select()` iterates, calls `probe()`, picks first `ok`. Runtime failover on failure. |
| **Doctor** | `autonomous-doctor`: print detected session, per-capability backend, `probe()` reason, missing tools, config path. `--json` and exit code for agents. |
| **Fake backends** | Implement `FakeScreenshot`, `FakePointer`, `FakeKeyboard`, `FakeWindows` that record calls and return configurable results. Use them for Stage 1–2 tests. |
| **Port KDE code** | Move current `screenshot.py` (spectacle), `control.py` (ydotool) into backend files with no behaviour change. Wrap their internals with the interfaces. |

---

## Stage 2 — X11 path under Xvfb (1–2 days)

| Task | Detail |
|---|---|
| **X11 screenshot** | Pillow `ImageGrab.grab()` for full; `flameshot gui` for region. Guard on `DISPLAY` and no `WAYLAND_DISPLAY`. |
| **X11 pointer** | `xdotool` for move_abs/move_rel/click/down/up/position. `xdotool getmouselocation` gives position. Guard on X11 session. |
| **X11 keyboard** | `xdotool type` / `key`. |
| **Xvfb CI** | Add a job that runs `Xvfb :99` and tests the X11 backends with the fake registry. |
| **Tests** | Integration test: `select_screenshot()` -> Pillow on X11, `capture()` -> file exists. Same for pointer. |

---

## Stage 3 — wlroots on headless sway (1–2 days)

| Task | Detail |
|---|---|
| **sway headless** | `WLR_BACKENDS=headless sway` in CI. |
| **wlroots screenshot** | `grim` + `slurp` for full/region. `grim` writes PNG. |
| **wlroots pointer** | `ydotool` (needs uinput). |
| **wlroots keyboard** | `wtype` (needs `zwp_virtual_keyboard_v1`). |
| **Position** | `hyprctl cursorpos` (if Hyprland). |
| **CI** | Add sway-headless job. |

---

## Stage 4 — GNOME Wayland (1–2 days)

| Task | Detail |
|---|---|
| **GNOME screenshot** | `gnome-screenshot` (full/region/cursor) where available. Fall back to portal. |
| **GNOME pointer** | `ydotool` (via uinput). |
| **Portal** | Only as last Wayland fallback. Implement with `jeepney`: subscribe to `Request.Response`, compute request path, handle codes 0/1/2, percent-decode URI. Add timeout. |
| **CI** | If feasible: headless Mutter via `dogtail/hermetic/mutter.py`, or skip. |

---

## Stage 5 — KDE Wayland (port existing code) (1 day)

| Task | Detail |
|---|---|
| **KDE screenshot** | `spectacle` (full/region/cursor). |
| **KDE pointer** | `ydotool`. |
| **KDE position** | KWin script reading `workspace.cursorPos`. |
| **Session gate** | Select KDE backends when `XDG_CURRENT_DESKTOP=KDE` and `WAYLAND_DISPLAY` set. |

---

## Stage 6 — Restructure, docs, doctor polish (1–2 days)

| Task | Detail |
|---|---|
| **Restructure** | Move `report.py` -> `report/pdf.py`, `new_report.py` -> `report/template.py`, `build_report.py` -> `report/build.py`. Add `report/__init__.py`. Keep `cli.py`, `config.py`, `process.py` at root. Add `automation/` subpackage. |
| **Rename** | Update `scripts/` wrappers, `docs/reference.md`, mkdocstrings paths, tests. |
| **Doctor polish** | `--json` output, exit code, per-distro package table. |
| **Docs** | Per-distro package names, HiDPI and multi-monitor notes, portal prompt caveat. |
| **Config** | `editor: null` default; editor order: config (explicit) -> $VISUAL -> $EDITOR -> opener. |
| **Build_report** | Accept `--no-capture`. Warn when `capture.sh` exists but is not executable. |
| **Front matter** | `yaml.safe_load` in `report.py`; strip matching quotes. |

---

## Acceptance criteria

1. On GNOME Wayland, `autonomous-shot --full` works with no KDE tools installed.
2. On X11, `autonomous-shot --full` and `autonomous-control` work through `xdotool` and `ImageGrab`.
3. `autonomous-doctor` names the backend in use and the tools that are missing.
4. `autonomous-control` raises `PointerError` and exits non-zero when `goto` does not converge; it never clicks.
5. `build-report` keeps figures referenced in `rapport.md`; warns about a non-executable `capture.sh`.
6. No hardcoded `/tmp/opencode` path, no unconditional `QT_QPA_PLATFORM=wayland`.
7. Title "TP n°3 : Réseaux" produces valid PDF and DOCX.
8. `autonomous-doctor --json` is machine-readable for agents.
9. No input action after failed positioning.
10. No files written outside `cwd` and `$XDG_RUNTIME_DIR`.
11. HiDPI crop test passes (on GNOME or sway where a compositor is available).
12. Multi-monitor origin test passes (on KDE or sway).

---

## Risks

| Risk | Mitigation |
|---|---|
| Portal is async, result is a D-Bus signal | Subscribe to `Request.Response` before the call. Use `jeepney`. Handle codes 0/1/2. Percent-decode the URI. Add timeout. |
| No standard Wayland pointer position | Gate xdotool on session. Add KWin script (`workspace.cursorPos`) and `hyprctl cursorpos` providers. Keep diff loop as last resort. |
| `mss` can't capture native Wayland | Removed from plan. Use Pillow `ImageGrab` on X11 only. Guard on session. |
| Xvfb can't test Wayland | Use `WLR_BACKENDS=headless sway` for wlroots. `dogtail/hermetic/mutter.py` for GNOME if feasible. |
| Feedback loop needs real screen | Harden the diff loop (M7). Simulator in tests gets noise, cursor shapes, acceleration, clock noise. Add manual calibration checklist. |
| HiDPI / fractional scaling | Require rect inside image. Check `STATE_SHOWING` in AT-SPI path. Document scaling limit. |
| Multi-monitor origins | Test negative origins on sway and KDE. |
| ydotool CLI versions | Probe daemon + uinput access. Warn on old CLI. |
| wtype on Mutter | `zwp_virtual_keyboard_v1` missing. Gate on wlroots. |
| Portal prompts on unsandboxed callers | Put portal last among Wayland options. Document the prompt. |
| Silent black or XWayland-only captures | Blank-frame check in every backend: raise `CaptureError` on uniform black image. |

---

## Effort estimates

| Work | Days |
|---|---|
| Stage 0: H1, H2, H3, M1, M12 + tests | 1–2 |
| Stage 1: session, contracts, registry, doctor, fakes, port KDE code | 2–3 |
| Stage 2: X11 under Xvfb | 1–2 |
| Stage 3: wlroots on headless sway | 1–2 |
| Stage 4: GNOME + portal (defer portal if time) | 1–2 |
| Stage 5: KDE Wayland (port) | 1 |
| Stage 6: restructure, docs, doctor polish, CI | 1–2 |
| VM validation (GNOME, sway, X11) | 2–3 |

**Total trimmed scope (KDE, X11, sway only):** ~11–15 days.

**Full scope (incl. GNOME + portal):** ~14–19 days.

---

## Top 3 to do next

1. **Fix H1, H2, H3, M1, M12 with tests (1–2 days).** They are real bugs and prerequisites for the plan.
2. **Build session detection, the contracts and `autonomous-doctor` with fakes.** Port the current KDE code into backend form with no behaviour change.
3. **Add the X11 path (xdotool plus Pillow `ImageGrab`) under Xvfb, then wlroots on headless sway.** This proves the abstraction cheaply.

## Top 3 NOT to do

1. **Don't start with the directory restructure and renames.** It is the riskiest churn and gives no user value.
2. **Don't build the portal backend, `pynput`, `mss`, `import` or `platformdirs` in Stage 1.** The portal is the costliest and least automatable path; the others add dependencies without covering new cases.
3. **Don't use binary presence as `available()`, or make xdotool's pointer position the Wayland answer.** Both give silent wrong results instead of clear errors.