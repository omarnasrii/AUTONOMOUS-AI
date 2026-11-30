# Review of AUTONOMOUS-AI at `11112ed`

Your local path was not reachable from my sandbox, so I reviewed a fresh clone of the GitHub repo. Your repo is untouched. The sandbox is Ubuntu 24.04 with Python 3.12, pandoc and wkhtmltopdf, but no Wayland, KDE, ydotool, flameshot or AT-SPI.

- **[V]** means I reproduced the problem by running it.
- **[R]** means I found it by reading the code only.

I took the four "deliberate" decisions (no PyPI, no TUI or progress bars, KDE Wayland as the only supported target, template as package data) as given.

## Verdict

**Code:** The structure is sound and CI is green. Three behaviours are wrong on common input (H1–H3). The fallback and error paths are mostly dead or untested.

**plan.md:** The direction is feasible, but not as written. It contradicts itself in places, starts with the wrong work, and cuts the abstraction in three wrong places. The effort estimate is about 2–3× too low.

## Checks run

| Command | Result |
|---|---|
| `pytest -q` | 43 passed. Coverage is 68%: `cli.py` 0%, `screenshot.py` 54%, `build_report.py` 66%, `control.py` 75%. |
| `ruff check src tests` | Clean. With `--select S,B,UP,SIM,RUF` it also flags `control.py:17-18` (S108) and an unused noqa at `screenshot.py:42`. |
| `mkdocs build --strict` | Passes. |
| `python -m build` | Passes. The wheel has `templates/report.md` and 5 entry points, but no `scripts/` or `exemples/`. |

---

# Part 1 — Code review

## High

**H1 · `build_report.py:31-43, 79-90` · dedupe deletes figures the report uses [V]**
- Two byte-identical PNGs: the alphabetically later one is `unlink`ed even when `rapport.md` references it. The build exits 0 and the PDF has a blank image (pandoc and WeasyPrint only warn).
- With no `capture.sh`, the "keeping existing figures" branch still dedupes. Hand-stored figures are destroyed and cannot be regenerated.
- *Fix:* delete only duplicates whose name does not appear in `rapport.md`, and only when `capture.sh` exists. Warn about the rest.

**H2 · `control.py:98-103, 54, 59, 69-77` · blind click [V]**
- `main()` calls `click()` unconditionally. With the pointer never detected, I got `Arrived at (0, 0)`, then `Clicked`, after 50 move calls.
- ydotool exit codes are ignored (`check` is never set). If `ydotoold` is down, every move is a silent no-op.
- `goto` returns the same shape whether it converged or ran out of iterations. `pos = cursor_pos() or pos` keeps stale state.
- *Fix:* `goto` raises `PointerError` or returns `(pos, ok)`. `main` exits non-zero without clicking. Use `check=True` on the ydotool calls.

**H3 · `new_report.py:63`, `report.py:95-100`, `build_report.py:108` · front matter parsed two different ways [V]**
- `title: TP n°3 : Réseaux` makes pandoc fail with a YAML parse error (exit 64). `build-report` dies at step 4 with no DOCX and no PDF.
- Quoting the title fixes pandoc, but `md2pdf` parses with Python-Markdown's `meta`, so the quotes are printed in the PDF. Your own `exemples/mockup-tp/rapport.md:2` shows this.
- A French " : " is typed in nearly every title.
- *Fix:* write the title with `json.dumps(title, ensure_ascii=False)`. In `report.py`, parse the `---` block with `yaml.safe_load` (pyyaml is already a dependency), or strip matching quotes in `get()`.

## Medium

**M1 · `control.py:17-19, 37-38`, `cli.py:2-6` · predictable shared temp path [V/R]**
- `os.makedirs("/tmp/opencode")` runs at import. `cli.py` imports `control`, so every command, including `autonomous-md2pdf`, creates it.
- The directory is 0755. Full-screen captures are left there for good, readable by other local users, with no cleanup.
- A pre-created symlink at that path makes spectacle write through it. Ruff flags it as S108.
- *Fix:* create a `tempfile.TemporaryDirectory()` inside `cursor_pos()`. Never create anything at import.
- `TOOLKIT.md:553` tells agents this path is "pre-approved". Update it together with the fix.

**M2 · `report.py:116` · WeasyPrint's default fetcher embeds local files [V]**
- `<link rel="attachment" href="file:///…">` in the Markdown embeds that file in the PDF (`/EmbeddedFile` present). It also fetches `http(s)` URLs.
- The input is your own Markdown in the common case. It matters because the README's headline flow is an agent processing content.
- *Fix:* pass a `url_fetcher` that allows only `data:` and files under the source folder. Document that a report folder is trusted input.

**M3 · `build_report.py:69-80` · `capture.sh` runs as arbitrary code, and a non-executable one is skipped silently [R]**
- A folder you didn't write runs its script when you build it.
- If `capture.sh` exists without the exec bit, the message says "no capture.sh" and figures go stale.
- *Fix:* warn when the file exists but is not executable. Consider a `--no-capture` flag.

**M4 · `report.py:111-113, 119-128` · the wkhtmltopdf fallback is unreachable and broken**
- When pango is missing, WeasyPrint's loader re-raises `OSError`, not `ImportError` (`weasyprint/text/ffi.py` `_dlopen`) [R]. So `except ImportError` never reaches the fallback.
- When forced, the temp HTML lives in `/tmp`, so relative images don't resolve. The PDF embeds a 16×16 broken-image icon instead of the figure [V, checked with `pdfimages -list`].
- *Fix:* remove the fallback. WeasyPrint is a hard dependency, and wkhtmltopdf is archived upstream. Catch `OSError` and print "install pango".

**M5 · `screenshot.py:132-138`, `76-86` · no check that a file was written [R]**
- `shot()` returns the path whether or not a file exists. A cancelled flameshot likely exits 0 with no file (my expectation, not verified).
- The settle `sleep` is only in `capture_fullscreen` (`:86`), not the `--full` path (`:135`). stderr is hidden in one spectacle call (`:83-84`) and shown in the other.
- *Fix:* one `_spectacle()` helper. After any capture, exit non-zero unless the output exists and is non-empty.

**M6 · `screenshot.py:44-47, 93-94, 106-115` · crop correctness [R]**
- `crop_image` pads out-of-bounds areas with black instead of failing.
- It applies AT-SPI logical coordinates to a physical-pixel screenshot, so fractional scaling gives a wrong crop.
- It never checks `STATE_SHOWING`. dogtail documents extents as meaningful only for visible, showing components.
- On Wayland, native clients usually can't report a global position.
- *Fix:* require the rectangle to lie inside the image and check visibility. Document the scaling limit.

**M7 · `control.py:40, 44-47` · hotspot detection [V]**
- It takes the bounding box of every changed pixel. A changing panel clock at the top-left returned `(5, 2)` for a pointer that was at `(200, 150)`.
- `ImageChops.difference` raises `ValueError` if the two captures differ in size.
- Bbox top-left is only the hotspot for the arrow cursor (`docs/scripts/control.md:38` admits this).
- *Fix:* choose the connected cluster nearest the expected position, and catch the size error.

**M8 · `build_report.py:46-52, 96-98`, `scripts/code2img:26`, `term2img:32` · ImageMagick 6 [V]**
- Only `magick` is accepted. Debian and Ubuntu's apt ImageMagick 6 ships `mogrify` and `convert` but no `magick`, and my sandbox matches that.
- Recompression is skipped silently, yet the build prints "N figure(s) recompressed".
- The `set -e` helper scripts abort after writing the PNG, so `exemples/mockup-tp/capture.sh` dies.
- *Fix:* resolve `magick mogrify`, then `mogrify`. Say "skipped" when neither exists.

**M9 · `install.sh:23, 27, 31-33, 36` [R]**
- `systemctl --user enable --now ydotool` runs under `set -e`. On distros with no such user unit it aborts before the Python install.
- Line 27 overwrites `a11y.conf` and changes every Qt app on the machine without asking.
- Line 36 says "source ~/.bashrc", but `environment.d` needs a re-login.
- `pipx install .` only works from the repo root. `pip install --user -e .` fails on externally-managed Pythons.
- It installs `okular`, which nothing uses. It omits `pygmentize` and `wkhtmltoimage`, which `code2img` and `term2img` need.

**M10 · `pyproject.toml:17, 23`, `README.md:145-150` · dependencies and install path**
- `playwright` is a hard dependency and nothing in `src/` imports it [V, grep]. Inside a pipx venv an agent's system Python can't use it anyway.
- `pyatspi` is a system package that pip can't provide. The README mixes `pipx install` with `pip install "autonomous-ia[auto]…"`, which land in different environments, so `shot --auto` can't work as documented.
- *Fix:* move `playwright` to a `web` extra. Document `pipx install --system-site-packages "autonomous-ia[auto] @ git+…"`.

**M11 · `new_report.py:57, 17-24` vs `build_report.py:57, 61` · the two workflows don't connect [V]**
- new-report writes `<slug>-<date>.md` and `<slug>-<date>-capture.sh`. build-report requires `rapport.md` and `capture.sh` and exits with "rapport.md not found". Nothing consumes the generated script.
- The generated script calls `./scripts/shot`, a repo-relative path that doesn't exist after a pipx install.
- *Fix:* have new-report create `<slug>/rapport.md` plus `capture.sh`, and call `autonomous-shot`.

**M12 · `process.py:18, 22` · `sys.exit` inside a library function**
- It kills any embedding process, and `except Exception` can't catch it.
- There is no timeout, so a hung flameshot or a prompting spectacle blocks forever.
- The failure message drops stderr. `check=False` is the default, so callers ignore failures (`control.py:54,59`, `screenshot.py:135,137`).
- *Fix:* raise `ToolError`, convert it to an exit in `cli.py`, and add a `timeout`. The plan's backends need this first.

**M13 · `screenshot.py:121-126` · unvalidated `name` [R]**
- `autonomous-shot ../../Pictures/x` writes outside `figures_dir`. Agents choose these names.
- An existing figure, including an annotated flameshot one, is overwritten silently.
- *Fix:* reject names where `Path(name).name != name`. Refuse to overwrite without a flag.

## Low

- **L1 · `report.py:99-104`** — `title`, `author` and `date` are unescaped. `<b>&</b>` goes straight into the HTML [V]. Use `html.escape`.
- **L2 · `new_report.py:31`, `tests/test_new_report.py:7`** — `slugify` drops accents. "TP Réseau" becomes `tp-r-seau` [V], and the test pins it. Normalise with NFKD.
- **L3 · `templates/report.md:7-8, 38`** — the two bold lines render as one paragraph [V]. The template also references a `figure1.png` that doesn't exist.
- **L4 · `report.py:138-140`** — `md2pdf a.md a.md` overwrites the source with a PDF [V]. Any existing PDF is replaced silently. Refuse `out == src`.
- **L5 · `exemples/mockup-tp/rapport.md:15`** — headings are numbered by hand while the CSS also numbers them. The PDF shows "1. 1. Objectif" [V].
- **L6 · `build_report.py:60, 108-110`** — the figures folder is hardcoded and ignores `figures_dir`. `--toc` applies to the DOCX only. Hand edits to `rapport.docx` are overwritten without warning.
- **L7 · `config.py:29, 37-39`** — non-mapping or invalid YAML gives a raw traceback. The default `editor="code"` means a config value can never be "unset", so `$EDITOR` could never take precedence.
- **L8 · `new_report.py:34-49, 67`** — `$VISUAL` and `$EDITOR` are ignored. `"code --wait"` fails `which()`. An existing capture script is overwritten.
- **L9 · `cli.py:2-6`, `screenshot.py:142`, `build_report.py:120`, `control.py:97`** — every command imports every module. The argparse program names (`shot`, `build-report`, `control.py`) differ from the installed command names.
- **L10 · CI and packaging**
  - `ci.yml:10` tests Python 3.11 only. `requires-python` says ≥3.10, and your example report mentions Python 3.15.
  - `release.yml` has no test gate and no tag-vs-version check.
  - The version is duplicated in `pyproject.toml:7` and `__init__.py:6`.
  - `pyproject.toml:2` allows `setuptools>=68`, but `license = "MIT"` (line 10) needs ≥77.
  - Tests run against `src` through `pythonpath`, so the built wheel is never exercised.
- **L11 · `screenshot.py:19-35`** — the Pillow import guard is dead code, since Pillow is a core dependency. dogtail matches the app name exactly (`:41`) and pyatspi by substring (`:55`).
- **L12 · `control.py:84`, `TOOLKIT.md:43`** — the unit name `ydotool` and the `/run/user/1000` socket path are hardcoded.

## Platform assumptions

- **Unconditional `QT_QPA_PLATFORM=wayland`** (`screenshot.py:78,134`): on an X11 session spectacle can't start, and stderr is discarded.
- **Hardcoded tools:** spectacle, flameshot, ydotool, `systemctl --user`, `/tmp/opencode`, `code` and a Flatpak app ID, `magick` (ImageMagick 7 only).
- **Pixel assumptions:** the pointer loop assumes 1:1 pixels and one monitor. HiDPI and negative multi-monitor origins aren't handled.
- **ydotool versions:** the Debian and Ubuntu archive versions of ydotool may predate the 1.0 daemon and CLI. I couldn't verify this here, so check it.

## Docs that contradict the code

| Where | Claim | Reality |
|---|---|---|
| `docs/config.md:37` | `shot` and `control` set `QT_QPA_PLATFORM` | Only `screenshot.py:78,134` does. `control.py:31` doesn't. |
| `config.example.yaml:6` | "first editor it finds on PATH" | Only the single `editor`, then a Flatpak VS Code, then `xdg-open` (`new_report.py:35-49`). |
| `README.md:190` | No page numbers: "install WeasyPrint" | It is a hard dependency. The real failure is missing pango, an `OSError` traceback. |
| `README.md:192`, `docs/scripts/build-report.md:21-22, 48-51` | A missing tool stops the build; ImageMagick is required | Recompression skips silently. The PDF and DOCX need neither ImageMagick nor `magick`. |
| `README.md:145-150`, `docs/scripts/shot.md:37-41` | pipx for core, pip for `[auto]` | Two separate environments, so the extra isn't visible to the installed command. |
| `README.md:62-64`, `docs/quickstart.md:19-25, 54-63` | new-report, then build-report | The filenames don't match (M11). |
| `docs/contributing.md:7, 36` | `cd autonomous-ia`; set the version in `pyproject.toml` | The clone directory is `AUTONOMOUS-AI`. The version also lives in `__init__.py`. |
| `TOOLKIT.md:347-395` | Embedded `control.py` | A divergent second copy: it sets `QT_QPA_PLATFORM` globally, has no `run()` wrapper, and hardcodes the threshold. |
| `TOOLKIT.md:43, 553` | Socket path and `/tmp/opencode` "pre-approved" | Machine-specific facts presented as general documentation. |
| `AGENTS.md:57-58` | "Only source in git: … `figures/`" | The next line and `.gitignore:15` say no figures are committed. |
| `packet-tracer.md:3` vs `README.md:126`, `AGENTS.md:52` | "Electron (likely)" | The README presents Playwright over CDP as the best path with no caveat. I believe Packet Tracer is Qt-based, but that is unverified. |

## Test gaps

- **Untested code:**
  - `cli.py` is entirely untested.
  - `screenshot.py`: the AT-SPI finders (`:39-60`), `capture_fullscreen` (`:78-86`) and the crop success path (`:106-118`).
  - `control.py`: `_snap` arguments (`:27-32`), `goto` non-convergence (`:77`) and `main`'s click path (`:98-104`).
  - `build_report.py`: running `capture.sh` (`:73-78`), recompress (`:48-52`) and the real build (`:106-116`).
  - `new_report.py`: all three `_open_editor` branches (`:35-48`).
  - `report.py`: the fallback (`:112-128`).
- **Missing error-path tests:**
  - missing tool, pandoc failure, `capture.sh` failure or non-executable
  - dedupe of a referenced file
  - a title containing " : "
  - an accented slug
  - failed `goto` must not click
  - `cursor_pos` with noise or mismatched sizes
  - `name` traversal
  - malformed config
- **Weak assertions:**
  - `test_report.py:43-49` only checks PDF size, so a missing image passes.
  - `test_screenshot.py:4-10` checks neither flags nor environment.
  - `test_control.py:70-83` mocks both `move` and `cursor_pos`, so the parking loop and command construction are never tested together.

---

# Part 2 — plan.md feasibility

## 2.1 Is the abstraction the right shape?

The idea of thin per-capability backends is right. The cuts are wrong in three places.

1. **Split `input` into `pointer` and `keyboard`.**
   - `wtype` can't move a pointer. With `ydotool` first in the order, `wtype` is only reached when ydotool is missing, and then `select("input")` returns a backend that can't run `goto`.
   - Add `key(combo)`, button down/up (for drag) and `scroll`. `TOOLKIT.md:68` shows agents already need raw `key` calls.
2. **`capture_full(output)` is missing a cursor option.**
   - The fallback loop depends on `spectacle -p` (`control.py:37-38`). Add `cursor: bool` and a capability flag.
   - Only some backends can do it (spectacle, grim, gnome-screenshot); the portal and flameshot can't.
3. **`a11y.find_window` conflates two things.**
   - Window geometry is compositor-specific (KWin, sway, hyprland, X11). Widget access through AT-SPI is not.
   - Make a `windows` backend for geometry. Leave AT-SPI to agents calling dogtail directly.
   - On Wayland, geometry from AT-SPI is often unavailable (M6).
4. **`available() -> bool` is too weak.**
   - "Binary on PATH" is not "works". ydotool needs a running daemon and uinput access. grim needs a screencopy protocol the compositor may not offer.
   - Use `probe() -> (ok, reason)`, and fall over at runtime to the next backend on failure.
5. **Add session detection.**
   - Gate selection on `WAYLAND_DISPLAY` and `DISPLAY`, plus `XDG_CURRENT_DESKTOP`. Selection depends on it, and the plan has none.
6. **Over-engineered:** 11 backend files plus two subpackages for about 10 lines of argv construction each. A table-driven registry in 3 modules does the same.
   - Also drop `pynput` and `select(prefer=)`; the config override and an env var cover it.

## 2.2 Detection order, entry by entry

| Entry | Realistic? | Problem |
|---|---|---|
| freedesktop portal | Good fallback, wrong as first | GNOME and KDE typically prompt unsandboxed callers (verify on a VM). It is async, and the result is a file URI to copy. It is the least automatable path, yet it is first and would displace spectacle on your own target. Put it last among Wayland options. |
| grim + slurp | wlroots only | Mutter lacks the screencopy protocol, and KWin has not historically offered it. `which grim` is true on KDE if the user installed it, so it would be selected and then fail. Gate on compositor or fall over. |
| spectacle | KDE | Fine. On non-KDE Wayland it routes through the portal and prompts. |
| gnome-screenshot | GNOME | Fine where installed. Newer GNOME doesn't ship it by default, and the Shell restricts who may call its screenshot D-Bus API, so the portal is the only other route there. |
| flameshot | Matrix says "X11/XWayland" | The code uses it today as the interactive Wayland default, and it needs the portal on Wayland. The matrix contradicts the code. Keep it as `capture_region` only. |
| mss | X11 only | Redundant: Pillow's `ImageGrab.grab()` (already core) does X11 through XCB [V, source], then falls back to gnome-screenshot, grim and spectacle. Under XWayland the XCB path succeeds with a partial or black image, so guard on session type. |
| import | X11 only | Redundant with the above. Remove. |
| ydotool | Works everywhere with uinput | Needs `ydotoold` and `/dev/uinput`. The archive version may use an older CLI, so probe the version. First place is wrong on X11, where xdotool gives absolute moves and position. |
| xdotool | X11 only | On Wayland it only affects XWayland clients, so `available()` is true but results are wrong. |
| wtype | Typing only | Needs `zwp_virtual_keyboard_v1`, which Mutter lacks. `README.md:128` recommends it on KDE, so verify that. |
| pynput | Remove | On Wayland it reaches only XWayland. It adds nothing xdotool doesn't, and it fails at import with no display, which breaks CI. |

Proposed order is keyed by session:

- **KDE Wayland:** spectacle, then portal.
- **wlroots:** grim.
- **GNOME Wayland:** gnome-screenshot, then portal.
- **X11:** Pillow `ImageGrab`.
- **Input:** xdotool on X11, ydotool on Wayland, wtype for typing on wlroots.

Add a blank-frame check to every backend: raise `CaptureError` on a uniformly black image.

## 2.3 The hard parts

- **Portal returns a D-Bus signal.**
  - Subscribe to `Request.Response` before making the call, computing the request path from your unique name plus the handle token. Add a timeout, handle response codes 0, 1 and 2, and percent-decode the returned URI.
  - The plan lists `dbus-next` as the dependency (`plan.md:47`) and then calls it unmaintained (`:230`). Use `jeepney`, or defer the portal entirely.
- **No standard Wayland pointer position.**
  - The mitigation at `plan.md:231`, "use xdotool when it exists", is wrong. On Wayland it reports stale or XWayland-only values, which is worse than `None`.
  - Gate it on session type. Add per-compositor providers instead: a KWin script reading `workspace.cursorPos` (you already use KWin scripting, `TOOLKIT.md:87`) and `hyprctl cursorpos`. Verify on your Plasma version.
  - Keep the screenshot-diff loop as the last resort, and harden it (M7).
- **`mss` can't capture native Wayland.** The plan says so, but needs the session guard and the blank-frame check, or the failure is a black image rather than an error.
- **Xvfb can't test Wayland.** True for Xvfb, but `plan.md:234` is too pessimistic.
  - A headless sway (`WLR_BACKENDS=headless`) can run grim, slurp and wtype in CI.
  - KWin (`--virtual`) and Mutter (`--headless`) are possible but costly. dogtail ships a hermetic Mutter harness (`dogtail/hermetic/mutter.py`).
- **The feedback loop needs a real screen.** Only to validate the physical model: acceleration, scaling, cursor shapes, clock noise and latency. The loop logic is testable today with a simulator (`test_control.py:6-22` already does this). Add noise, cursor shapes and acceleration to the simulator, plus a manual calibration checklist.

## 2.4 Effort estimates

Stage 1 at 3–5 days and Stage 2 at 2–3 days are plausible only for a trimmed scope. My estimates are judgement, not measurements.

| Work | Days |
|---|---|
| Restructure (touches the `scripts/*` wrappers' `python -m` calls, `docs/reference.md`, mkdocstrings paths and tests) | 1 |
| Portal backend, done robustly | 2–3 |
| X11, wlroots and GNOME backends | 2–3 |
| `goto` rewrite and fallback | 0.5–1 |
| `install.sh` plus per-distro package names verified in VMs | 1 |
| VM validation (GNOME, sway, X11), which the plan lists but doesn't estimate | 2–3 |
| Fake-backend tests, which the plan puts in Stage 2 but must be written alongside backends | 1–1.5 |
| `doctor` | 1 |
| CI (Xvfb, sway headless) | 1.5–2 |
| Fixing Part 1 issues (not in plan) | 1–2 |

- **As written:** 3–4 weeks, against the plan's "about one week" (`plan.md:249`).
- **Trimmed** (no portal, no pynput, mss or import, no renames; KDE, X11 and sway only): 7–9 days.

## 2.5 Is the report/ and automation/ split justified?

- **The seam claim is accurate.** `build_report.py:78` runs `capture.sh` as an opaque program.
- **The real coupling is import-time side effects**, not layout: `control.py:19` and the eager imports at `cli.py:2-6`. Lazy imports and a side-effect-free `control.py` give the isolation for about 10 lines.
- **Create `automation/`, because the backends need a home. Don't rename the report modules.** Renaming `report.py` to `pdf.py` and the others adds churn across the docs, wrappers, tests and mkdocstrings for no gain.
- **Dependencies should follow system-package reality.**
  - The heavy pieces are system libraries (pango for reports, `pyatspi` for AT-SPI), not Python imports.
  - An `a11y` extra can't deliver `pyatspi` into a pipx venv.
  - Keep one AT-SPI library, not two (`screenshot.py:63-73`).
  - Decide `playwright` explicitly (an extra).
- **Skip `platformdirs`.** `config.py:18-21` is already correct, and the library only matters for Windows and macOS, which are out of scope.

## 2.6 Concrete changes to plan.md

1. **`:17-18` vs `:39-41`:** these contradict. One says make the automation dependencies optional, the other says it must not sit behind an extra. Delete the first.
2. **`:42-50` dependency block:**
   - Remove `dbus-next`; add `portal = ["jeepney"]` only if you build the portal.
   - Make the `playwright` decision explicit; it is silently dropped.
   - If you rename `auto` to `a11y`, update `README.md:149` and `shot.md:40`.
3. **`:173`:** delete. Pillow is already core (`pyproject.toml:16`).
4. **`:175`:** delete (`platformdirs`).
5. **`:64-98` structure:** add only `automation/` with `session.py`, `errors.py` and three or four registry modules. Keep the report modules flat.
6. **`:107-123` contracts:** rewrite as follows.

   ```python
   Screenshot.capture(out, *, cursor=False, region=None); probe()->(ok, reason)
   Pointer: move_rel, click(button, count), down/up, position()->tuple|None, move_abs?
   Keyboard: type_text, key(combo)
   Windows: geometry(app)->Rect|None
   ```
7. **`:158-163` detection order:** replace with the session-keyed order from 2.2. Add runtime failover and the blank-frame check.
8. **`:181`:** set `QT_QPA_PLATFORM` only if `WAYLAND_DISPLAY` is set, and only for the spectacle call.
9. **`:183` `goto` rewrite:** add "abort without clicking on non-convergence" (H2), the session gate for xdotool position, and KWin and hyprland providers before the diff loop.
10. **`:185` editor order:** config (explicit), then `$VISUAL`, then `$EDITOR`, then the opener. The config default must become `None`.
11. **`:187` build_report item:** the diagnosis is wrong. The actual bug is the silent skip of a non-executable `capture.sh` (M3).
12. **`:196-207`:** move `doctor` and the fake-backend tests into Stage 1.
    - Name it `autonomous-doctor`. The plan says `autonomous doctor`, and no `autonomous` entry point exists.
    - Add `--json` and an exit code, since agents are the headline user.
13. **`:205` Xvfb item:** add a sway-headless CI job, and `@pytest.mark.display` skip markers.
14. **`:211-220` acceptance:** add "no input action after failed positioning", "no files outside cwd and `$XDG_RUNTIME_DIR`", and a HiDPI crop test. Make #1 conditional on gnome-screenshot being installed or the portal permission being granted.
15. **`:229-236` risk table:**
    - Fix the xdotool-on-Wayland row.
    - Add rows for HiDPI and fractional scaling, multi-monitor origins, ydotool CLI versions, wtype and compositor protocol support, portal prompts, and silent black or XWayland-only captures.
16. **`:248-249` estimate:** replace with the figures in 2.4.
17. **Add a Stage 0:** fix H1–H3, M1 and M12, and add tests. `process.run` raising and a safe temp directory are prerequisites for the backends.
18. **Reorder the stages:**
    1. Stage 0.
    2. Session detection, contracts and `doctor` with fakes.
    3. Port the existing KDE code into backend form with no behaviour change.
    4. X11 (xdotool plus Pillow `ImageGrab`) under Xvfb. It exercises the absolute-pointer branch.
    5. wlroots on headless sway.
    6. GNOME, with the portal last.
    7. Restructure and renames only if you still want them.

---

## Top 3 to do next

1. **Fix H1, H2, H3, M1 and M12 with tests (1–2 days).** They are real bugs and prerequisites for the plan.
2. **Build session detection, the contracts and `autonomous-doctor` with fakes.** Port the current KDE code into backend form with no behaviour change.
3. **Add the X11 path (xdotool plus Pillow `ImageGrab`) under Xvfb, then wlroots on headless sway.** This proves the abstraction cheaply.

## Top 3 NOT to do

1. **Don't start with the directory restructure and renames.** It is the riskiest churn and gives no user value.
2. **Don't build the portal backend, `pynput`, `mss`, `import` or `platformdirs` in Stage 1.** The portal is the costliest and least automatable path; the others add dependencies without covering new cases.
3. **Don't use binary presence as `available()`, or make xdotool's pointer position the Wayland answer.** Both give silent wrong results instead of clear errors.
