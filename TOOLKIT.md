# AUTONOMOUS_IA — Automation Toolkit

Reference for GUI, web, and desktop automation on this machine.
Also covers document work, such as comptes rendus.
Read this before you start a task in this folder.

## How tasks start

The user starts **every** task by asking the agent in this CLI session.
The agent runs the commands in this file.
The user does not run scripts by hand.
The user does not need to set up hotkeys.

The commands in this file are what the agent executes on request.
The user speaks in plain words. Example: the user says "make me a report for
TP 3", and the agent runs the whole pipeline in one step with
`autonomous-run-tp`. The agent picks the command, not the user.

## Environment

| Item | Value |
|---|---|
| OS | Fedora 45 |
| Desktop | KDE Plasma 6 (`KDE_SESSION_VERSION=6`) |
| Session | Wayland (`XDG_SESSION_TYPE=wayland`, `WAYLAND_DISPLAY=wayland-1`) |
| X11 fallback | XWayland on `DISPLAY=:0` (do not rely on it) |
| Shell paths | `~/.local/bin` holds Node/npm |

Wayland is the important fact. It removes X11 tools (`xdotool`, `wmctrl`) and
blocks global input. Use the tools below instead.

## Installed services

All tools are free and open source.

### 1. Input injection

| Tool | Version | Path |
|---|---|---|
| ydotool | 1.0.4 | `/usr/bin/ydotool` |
| wtype | 0.4 | `/usr/bin/wtype` (installed, unusable here) |

**ydotool** sends mouse and keyboard events through a uinput daemon. The daemon
(`ydotoold`) runs as a user service and listens on `/run/user/1000/.ydotool_socket`.

Check the daemon first:

```bash
systemctl --user is-active ydotool   # must print: active
ls -l /run/user/1000/.ydotool_socket
```

Two gotchas cost time. Remember them:

1. **No absolute mouse.** The virtual device reports `EV=7` (no `EV_ABS`).
   `ydotool mousemove -a -x N -y N` silently does nothing. Use **relative**
   moves only: `ydotool mousemove -x DX -y DY`.
2. **A left click needs `0xC0`.** `ydotool click 0x00` selects the button but
   does nothing. Use:

```bash
ydotool click 0xC0          # left click (down + up)
ydotool click 0x41          # right button down
ydotool click 0x82          # middle button up
```

Keys:

```bash
ydotool type "hello world"  # type a string
ydotool key 28              # press Enter (keycode)
ydotool key 125:1 125:0     # press Super (down:up)
```

Relative moves need a known start point. Use the helper in
[Pointer control helper](#pointer-control-helper) below.

**wtype** is the Wayland-native text tool. **It does not work on this desktop.**
KWin here lacks the virtual-keyboard protocol, and `wtype` prints
`Compositor does not support the virtual keyboard protocol`. Use `ydotool` for
text and keys. The pixel backend and `autonomous-tp` do this.

The commands below are for a compositor that supports it:

```bash
wtype "some text"           # type text
wtype -k Return             # press a named key
wtype -M ctrl -k c -m ctrl  # press Ctrl+C (-M modifier down, -m up)
```

### 2. Window control (KWin scripting)

KDE has no `wmctrl` or `kdotool` here. Control windows through KWin's D-Bus
scripting API instead. `qdbus` is **not** installed. Use `gdbus`.

Load and run a script:

```bash
gdbus call --session --dest org.kde.KWin --object-path /Scripting \
  --method org.kde.kwin.Scripting.loadScript /path/to/script.js
gdbus call --session --dest org.kde.KWin --object-path /Scripting \
  --method org.kde.kwin.Scripting.start
```

Example `script.js` — focus and maximize a window by caption:

```javascript
function main() {
    var wins = workspace.windowList();
    for (var i = 0; i < wins.length; i++) {
        var w = wins[i];
        if ((w.caption || "").toLowerCase().indexOf("stremio") !== -1) {
            w.setMaximize(true, true);
            workspace.activeWindow = w;
        }
    }
}
main();
```

Useful window fields: `w.caption`, `w.resourceClass`, `w.minimized`,
`w.frameGeometry`, `w.desktops`. Useful calls: `w.setMaximize(b,b)`,
`workspace.activeWindow = w`, `w.closeWindow()`.

`print()` inside a KWin script does not reach a visible log. To inspect values,
write them into the window title or use `callDBus`.

### 3. Accessibility (AT-SPI) — preferred path

| Tool | Version | Path |
|---|---|---|
| python3-pyatspi | 2.58.2 | Python module |
| at-spi2-core | 2.62.2 | bus + `at-spi2-registryd` |
| python3-dogtail | 2.0.4 | Python module |
| accerciser | 3.48.0 | `/usr/bin/accerciser` |

This is the fastest and most stable route **when the app exposes a tree**.
Click by name and role, not by pixel.

Verify the bus is alive:

```bash
python3 -c "import pyatspi;d=pyatspi.Registry.getDesktop(0);print(d.childCount)"
```

Qt apps on KDE need accessibility forced on. Set this once:

```bash
echo 'QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1' >> ~/.config/environment.d/a11y.conf
```

Or turn on **System Settings → Accessibility**. Without it, Qt apps (Dolphin,
Kate, Konsole) do not appear in the tree.

dogtail example:

```python
from dogtail.tree import root
app = root.application('dolphin')
app.child('Search').click()
# app.child('Search').typeText('foo')
```

pyatspi example (no dogtail needed):

```python
import pyatspi
desktop = pyatspi.Registry.getDesktop(0)
app = [a for a in desktop if a.name == 'dolphin'][0]
frame = [c for c in app if c.getRoleName() == 'frame'][0]
print(frame.name)                      # window title
for node in frame:                     # walk children
    print(node.getRoleName(), node.name)
```

Discover what to target with the **accerciser** GUI. Point it at a window and
read the tree. Copy the node path from there.

**Coverage limit:** Qt and GTK expose a full tree. Electron, WebKit shells
(Stremio), and custom-drawn UI expose little or nothing. For those, fall back to
the pointer helper.

### 4. Screenshots

| Tool | Version | Path |
|---|---|---|
| spectacle | 6.8.3 | `/usr/bin/spectacle` |
| ImageMagick | 7.1.2-36 | `/usr/bin/magick` |

spectacle on Wayland needs `QT_QPA_PLATFORM=wayland` when run headless.

```bash
QT_QPA_PLATFORM=wayland spectacle -b -n -f -o shot.png   # full screen
QT_QPA_PLATFORM=wayland spectacle -b -n -f -p -o s.png   # include pointer
```

Flags: `-b` background, `-n` no notify, `-f` fullscreen, `-p` include pointer,
`-r` region, `-u` window under cursor.

Note: `spectacle` prints `0 110` on success. Ignore it.

ImageMagick (v7 — use `magick`, not `convert`):

```bash
magick in.png -crop 200x200+50+50 +repage out.png   # crop
magick a.png b.png +append side.png                 # side by side
compare -metric AE a.png b.png null:                # count differing pixels
```

### 5. Web and Electron automation

| Tool | Version | Path |
|---|---|---|
| Playwright | 1.65.1 | `npx playwright` |
| Node | v24.22.2 | `~/.local/bin/node` |
| Browsers | chromium 1255, firefox 1572, webkit 2388 | `~/.cache/ms-playwright` |

```bash
npx playwright install          # if a browser is missing
```

Run a script:

```javascript
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ headless: false });
  const p = await b.newPage();
  await p.goto('https://example.com');
  console.log(await p.title());
  await b.close();
})();
```

For a headed browser to show on screen, run from the desktop session. Playwright
also drives Electron/CEF apps through `connectOverCDP` when the app opens a
debug port.

### 6. Clipboard

| Tool | Version |
|---|---|
| wl-clipboard (wl-copy / wl-paste) | 2.3.0 |

```bash
wl-copy "text"            # set clipboard
wl-paste                 # read clipboard
```

### 7. Python helpers (pip, not rpm)

| Package | Version | Use |
|---|---|---|
| opencv-python-headless | 5.1.0.95 | template match, image ops |

`cv2.matchTemplate(..., cv2.TM_CCOEFF_NORMED)` finds a small image inside a
screenshot. Use it to locate icons or widgets by appearance.

### 8. Documents and reports (comptes rendus)

| Tool | Version | Source | Use |
|---|---|---|---|
| LibreOffice Writer | 26.8.3 | dnf (installed) | Write `.odt` / `.docx`, export PDF |
| Okular | 26.08.3 | dnf (installed) | Read and annotate PDF |
| python3-markdown | 3.11 | dnf (installed) | Markdown to HTML |
| wkhtmltopdf | 0.12.6 | dnf (installed) | HTML to PDF (fallback) |
| WeasyPrint | 70.0 | pip `--user` (installed) | HTML to PDF (preferred) |
| pandoc | 3.7.0.2 | dnf `pandoc-cli` (installed) | Convert to DOCX, EPUB, LaTeX, HTML |

Fedora splits pandoc into two packages: `pandoc-cli` (the binary) and
`pandoc-common` (data files). Search for `pandoc-cli`, **not** `pandoc`.
A `dnf search pandoc` gives nothing useful.

#### Markdown to PDF: `autonomous-md2pdf`

The command converts a Markdown file to a styled A4 PDF. It uses WeasyPrint
when present and falls back to wkhtmltopdf. It reads YAML front matter for the
title, author, and date.

```bash
cd ~/AUTONOMOUS_IA
autonomous-new-report "TP 1 Reseaux"       # start from the template
$EDITOR tp-1-reseaux-<date>.md
autonomous-md2pdf tp-1-reseaux-<date>.md   # writes <name>.pdf
autonomous-md2pdf in.md out.pdf            # explicit output path
```

The installed commands are on `PATH` after `pip install -e .`.

Output features: A4 page size, 20/16 mm margins, page numbers (`2 / 2`), styled
tables, code blocks, and blockquotes. Relative image paths resolve against the
input folder. Keep figures in `figures/`.

#### Optional Typst engine

`autonomous-md2pdf --typst report.md` uses pandoc with the typst PDF engine.
It needs the `typst` binary and `pandoc`. Use it for reports with formulas.
The default WeasyPrint engine keeps the report CSS.

#### Docling for PDF input

Install the optional extra with `pip install -e ".[input]"`. Then convert a
PDF brief in `input/` with `docling input/<file>.pdf --to md`. The command
is not part of the report pipeline.

#### pandoc (other formats)

Use pandoc for formats that `md2pdf` does not produce.

```bash
pandoc report.md -o report.docx                          # Word
pandoc report.md -o report.epub                          # EPUB
pandoc report.md -o report.tex                           # LaTeX
pandoc report.md -s -o report.html                       # standalone HTML
pandoc report.md -o report.pdf --pdf-engine=weasyprint   # PDF
```

For a styled PDF, prefer `autonomous-md2pdf`. It applies the report CSS.
pandoc's own PDF output is unstyled.

#### Template

`src/autonomous_ia/templates/report.md` is a French TP skeleton. Its sections are objectif,
matériel, manipulations, résultats, difficultés, and conclusion. It starts with
YAML front matter:

```yaml
---
title: Compte rendu — TP n°
author: Nom Prénom
date: 2026-11-30
---
```

#### Plan-driven TP: `autonomous-tp`

Use this path when the TP needs several figures and a proof for each one. The
plan states the consignes, the actions, and the checks that prove each capture.

```bash
autonomous-tp template --app packet-tracer --report tps/tp3  # starter plan from the cheatsheet
autonomous-tp validate --plan plan.json                # reject a bad plan, list hints, start nothing
autonomous-tp run --plan plan.json --report tps/tp3    # figures, evidence, run.json
autonomous-tp author --plan plan.json --report tps/tp3 # rapport.md from passing evidence
autonomous-tp replay --run tps/tp3/run.json            # re-check the figure hashes
autonomous-tp lint --report tps/tp3                    # report violations as JSON
```

The runner picks a backend by capability: CDP when the app answers on its port,
AT-SPI when the window is in the tree, then pixels (KWin focus plus a capture).
It stops on a failed check, a repeated action, two actions without progress, the
action budget, or the deadline. Keyboard input uses `ydotool`, because `wtype`
does not work here.

Each capture writes `figures/<name>.evidence.json`. The run writes
`evidence.jsonl` and `run.json`. The author writes a figure only when its record
passes and the file exists, and a result row only for a text check that passed.
`build-report` rejects a failed record from `evidence.jsonl`, or from the
figure sidecars when no `evidence.jsonl` exists. The `window_title` assertion
compares the text with the real window title.

OpenCode exposes the same path as the tools `tp_plan_validate`, `tp_run_plan`,
and `tp_lint_report`.

#### Gotchas

- **wkhtmltopdf uses unpatched Qt here.** It silently ignores page numbers and
  all `--footer-*` flags. WeasyPrint fixes this.
- **The raw one-liner is weak.**
  `python3 -m markdown x.md | wkhtmltopdf - x.pdf` runs, but it gives no page
  setup and no page numbers.
- **`pip install --user` puts WeasyPrint in `~/.local`.** The harness blocks
  `sudo`, so user installs are the only option.

#### Report extras (installed)

| Package | Version | Use |
|---|---|---|
| flameshot | 14.0.0 | Screenshot with annotations (arrows, boxes, text) |
| asciinema | 3.2.0 | Record a terminal session as a replayable cast |
| xournalpp | 1.3.8 | Annotate PDFs and slides by hand |
| dia | 0.97.3 | Draw network and system diagrams |
| glow | 3.0.0 | Preview Markdown in the terminal |
| hunspell-fr | 7.7 | French dictionary |

`aspell-fr` is not installed. It is only needed for the `aspell` CLI.
LibreOffice uses `hunspell-fr`.

## Pointer control helper

The shipped module is `src/autonomous_ia/control.py`. Use it, do not copy it.

```python
from autonomous_ia import control
control.check_ydotoold()   # warn when the service is down
control.goto(45, 325)      # move the pointer to screen (45, 325)
control.click()            # left click
control.move(10, 0)        # relative move
```

**How `goto` works, and why.** Cursor detection reads the wrong position on this
compositor: it returns a fixed screen row, so a feedback loop cannot converge.
`goto` therefore parks the pointer past the top-left corner twice, then moves
once by the target in screen pixels. ydotool moves 1:1 with no acceleration, so
one move lands on target. Verify a click by its effect, not by the cursor.

`cursor_pos()` still exists. Do not trust its result on this desktop.

The pointer helpers need `ydotoold` (`systemctl --user is-active ydotool`).

## Stop and destructive actions

- Stop a run: create `/tmp/autonomous-ia.stop` (or the path in
  `AUTONOMOUS_IA_STOP_FILE`) or press Ctrl+C. `Session` checks the stop guard
  before each action.
- Destructive actions (`delete`, `drop table`, `truncate`, `erase`, `mkfs`,
  `rm -rf`, `shutdown`, `send mail`) are refused unless you pass
  `--allow-destructive` or set `AUTONOMOUS_IA_ALLOW_DESTRUCTIVE=1`.
- A pixel click fails when the window moved more than 4 px since the last
  observation. The check reads the window rectangle through AT-SPI.
- Error text passes through `redact()`. Keys come from the environment only.
- `autonomous-plan` runs a light model loop. Set `PLANNER_API_URL`,
  `PLANNER_API_KEY`, and `PLANNER_MODEL`. See `docs/scripts/plan.md`.
- `autonomous task --report DIR` runs the whole workflow: check plan, open app,
  capture, author, lint, build, replay. `autonomous doctor --plan PATH` checks
  the setup and the exact facts a plan needs.
- One run holds a desktop lock. A second run stops with a clear message.
- The optional overlay shows a top-edge gradient glow (3 colors at most) and
  floating outlined status text while a run works. Captures hide it. Set
  `AUTONOMOUS_IA_OVERLAY=0` to turn it off. See `docs/scripts/task.md`.
- Full rules: `docs/safety.md` and `SECURITY.md`.

## Folder layout

| Path | Contents |
|---|---|
| `TOOLKIT.md` | This reference file. |
| `autonomous-run-tp` | Whole pipeline in one step: source, launch, validated capture, PDF/DOCX. |
| `autonomous` | Unified CLI: `autonomous task`, `autonomous doctor`, `autonomous status`, `autonomous overlay`, `autonomous tools`, and the other tools. |
| `autonomous-tp` | Plan runner: template, validate, run, author, replay, lint. Writes evidence and a manifest. |
| `autonomous-plan` | Light model planning loop: observe, command lines, controller. Supports `--dry-run`, `--save-plan`, `--window-only`, and `--mask`. |
| `autonomous-mcp` | MCP stdio server for `observe`, `run_goal`, `status`, `stop`, and `save_plan`. |
| `autonomous-md2pdf` | Markdown to PDF converter (A4, page numbers). |
| `autonomous-build-report` | Rebuild a report folder from source. Enforces the storage rules. |
| `scripts/code2img` | Source file to syntax-highlighted PNG. |
| `scripts/term2img` | Captured output to terminal-style PNG. |
| `autonomous-new-report` | Start a report from the template. |
| `autonomous-shot` | Screenshot into `figures/`. Supports `--validate` and `--cdp-port`. |
| `src/autonomous_ia/templates/report.md` | Compte-rendu template. |
| `input/` | Your TP data: consignes, references, SQL, project files. The agent reads it. Content is not committed. |
| `output/` | Generated reports (PDF, DOCX). Content is not committed. |
| `tps/` | Report source per run (`rapport.md`, `capture.sh`, `figures/`). The agent's work area. Content is not committed. |
| `exemples/` | Worked examples. |
| `figures/` | Screenshots for reports. |
| `.vscode/` | Editor tasks and snippets. |
| `~/.config/autonomous-ia/cheatsheet.yaml` | Machine-specific values (ports, database, container). Not in git. |

## Storage rules

Every report folder follows these rules. `autonomous-build-report` enforces them.

0. **Use the three root folders.** Put source data in `input/`. The agent
   writes the report source to `tps/` and the final reports to `output/`.
   Never write a report, a figure, or a PDF into the repo root.

1. **Do not store generated files.** Keep `rapport.md`, the code, and
   `capture.sh`. Regenerate figures and outputs on demand.
2. **One figure per unique content.** Never save the same image twice.
   `build-report` removes exact duplicates.
3. **Recompress every PNG.** `wkhtmltoimage` writes PNGs about 20 times too
   large. `magick mogrify -strip -define png:compression-level=9` fixes this
   with no quality loss.
4. **One deliverable per format.** Keep `rapport.docx`. Keep `rapport.pdf` only
   if the TP wants it. Delete superseded files.
5. **Do not commit build artifacts.** `figures/*.png`, `*.docx`, and `*.pdf`
   are regenerable.

### Canonical report folder

| Path | Keep? |
|---|---|
| `rapport.md` | Yes — the source. |
| `capture.sh` | Yes — regenerates the figures. |
| `<code>.py` | Yes — the code under test. |
| `figures/*.png` | No — regenerate. |
| `rapport.docx` | No — build. |
| `rapport.pdf` | No — build. |

### Rebuild a folder

```bash
autonomous-build-report exemples/mockup-tp
```

The script runs `capture.sh`, removes duplicate figures, recompresses the PNGs,
then builds `rapport.docx` and `rapport.pdf`. The PDF and DOCX go to `output/`,
and the build removes them from the source folder.

### Validated capture

Turn on validation so no error image enters the report.

- Add `--validate` to check the image for errors (OCR, needs tesseract).
  Validation waits for two identical frames before it checks the image.
- Add `--mask X Y W H` to ignore a volatile region in a visual regression
  baseline. Repeat the flag for more regions. The visual regression check
  needs `scikit-image` (install the `capture` extra). A missing package is a
  failure, not a pass.
- Add `--cdp-port <port>` for an Electron app. The tool then fixes the error
  through the app and retakes the image. It retries up to `--max-retries`.
- Native apps get a small AT-SPI fix first: the tool clicks an allowlist
  button inside a dialog or alert window only, such as OK, Close, or Retry,
  before the retake.
- Optional remote VLM check: set `AUTONOMOUS_IA_VISION=1` and the
  `VISION_API_URL`, `VISION_API_KEY`, `VISION_MODEL` variables to an
  OpenAI-compatible endpoint. No local model is needed. Low-confidence OCR
  calls this endpoint for a second transcript. Set
  `VISION_OCR_MIN_CONFIDENCE` to change the trigger (default `0.5`). A
  provider error does not stop the capture.
- OCR results are cached by image hash in
  `~/.cache/autonomous-ia/ocr`. Set `AUTONOMOUS_IA_OCR_CACHE` to change the
  folder.

Read the port, database name, and container name from the cheatsheet
(`~/.config/autonomous-ia/cheatsheet.yaml`). Never hardcode them.

### Measured result

The mockup went from 3.3 MB to 420 KB (about 8 times smaller) with no quality
loss. The code image alone went from 1563 KB to 76 KB.

## Fast workflow

The agent runs these steps on request. A TP takes seconds.
The user only asks. For example: "make me a report for TP 3".

### One step (preferred)

```bash
autonomous-run-tp --title "TP 3 - VLAN" --steps '[...]' --validate
# -> report source, figures, and PDF/DOCX. Prints JSON with the paths.
```

The PDF and DOCX are named after the title and replace the previous run:
`output/tp-3-vlan.pdf`. Add `--dry-run` to review the capture script before any
app starts. OpenCode also exposes this as the native tool `run_tp`.

For several consignes with one proof each, use `autonomous-tp` instead. See
[Plan-driven TP](#plan-driven-tp-autonomous-tp).

For a goal where the model plans the steps, use `autonomous-plan --goal "..." --app <name>`.
It uses the same controller, stop guard, and destructive check. See
`docs/scripts/plan.md`.

### Or step by step

```bash
cd ~/AUTONOMOUS_IA
autonomous-new-report "TP 3 - VLAN"   # 1. start
autonomous-shot vlan-trunk            # 2. capture each proof (add --validate)
autonomous-md2pdf tp-3-vlan-2026-11-30.md  # 3. build the PDF
```

In VS Code: **Ctrl+Shift+B** builds the open file. **Ctrl+Shift+P → Tasks: Run
Task → Build and open PDF** builds and opens it.

### Editor integration

| File | Gives you |
|---|---|
| `.vscode/tasks.json` | `Ctrl+Shift+B` build, open PDF, new report, screenshot |
| `.vscode/markdown.code-snippets` | `tp-section`, `tp-fig`, `tp-code`, `tp-table` |

Type a snippet prefix in a Markdown file and press Tab.

### Desktop hotkeys (optional)

The agent runs every command above directly. Hotkeys are only a convenience for
the user, not a requirement. A task never depends on a hotkey.

To add them: System Settings → Shortcuts → Custom → Edit → New → Command or
Script.

| Key | Command | Action |
|---|---|---|
| `Meta+R` | `autonomous-new-report` | New report |
| `Print` | `autonomous-shot` | Screenshot to `figures/` |
| `Meta+P` | `bash -lc 'cd ~/AUTONOMOUS_IA && autonomous-md2pdf "$(ls -t *.md \| head -1)"'` | Build newest report |

### The whole chain

```bash
cd ~/AUTONOMOUS_IA
autonomous-new-report "TP 3 - VLAN"          # 1. start
autonomous-shot vlan-topology --validate     # 2. capture each proof
autonomous-md2pdf tp-3-vlan-2026-11-30.md    # 3. build the PDF
```

## Where to find resources

| Resource | Location |
|---|---|
| ydotool | https://github.com/ReimuNotMoe/ydotool |
| wtype | https://github.com/atx/wtype |
| KWin scripting API | https://develop.kde.org/docs/plasma/kwin/ |
| KWin D-Bus (gdbus) | `gdbus introspect --session --dest org.kde.KWin --object-path /KWin` |
| AT-SPI / pyatspi | https://gitlab.gnome.org/GNOME/pyatspi2 |
| dogtail | https://gitlab.com/dogtail/dogtail |
| accerciser | https://gitlab.gnome.org/GNOME/accerciser |
| Playwright | https://playwright.dev/ |
| ImageMagick | https://imagemagick.org/ |
| OpenCV matchTemplate | https://docs.opencv.org/4.x/d4/dc6/tutorial_py_template_matching.html |
| pandoc | https://pandoc.org/ |
| WeasyPrint | https://weasyprint.org/ |
| Python-Markdown | https://python-markdown.github.io/ |
| wkhtmltopdf | https://wkhtmltopdf.org/ |
| LibreOffice | https://www.libreoffice.org/ |
| Fedora packages | `dnf search <name>`, `rpm -q <name>` |

## OpenCode plugins and skills

### Installed (global)

| Plugin | Config | Purpose |
|---|---|---|
| `@dietrichgebert/ponytail` | `~/.config/opencode/opencode.jsonc` | Concise agent output, lazy senior dev mode |
| `context7` MCP | `~/.config/opencode/opencode.jsonc` | Up-to-date library docs on demand |
| `@playwright/cli` | Global npm | `playwright-cli` interactive browser automation |

### Installed (project)

| Plugin / Skill | Location | Purpose |
|---|---|---|
| `opencode-agent-skills` | `.opencode/plugins/node_modules/` | Dynamic skill discovery from `.opencode/skills/`, `~/.config/opencode/skills/` |
| `playwright-cli` skill | `.opencode/skills/playwright-cli/` (symlink to `.claude/skills/`) | Interactive Playwright commands for quick browser tasks |
| `packet-tracer` skill | `.opencode/skills/packet-tracer/` | Cisco Packet Tracer automation (CLI + KWin + pixel fallback) |
| `mysql-workbench` skill | `.opencode/skills/mysql-workbench/` | MySQL Workbench automation (CDP + AT-SPI + KWin) |
| `terminal` skill | `.opencode/skills/terminal/` | Terminal automation (ydotool + clipboard + KWin) |

### Quality Skills (accuracy, error handling, reliability)

| Skill | Source | Location | What It Improves |
|---|---|---|---|
| `systematic-debugging` | osmontero/opencode-skills | `.agents/skills/` → `.opencode/skills/` | Flaky captures, intermittent failures — root-cause before fix |
| `verifying-before-completion` | osmontero/opencode-skills | `.agents/skills/` → `.opencode/skills/` | Fresh evidence required before "done" (run mockup TP) |
| `test-driven-development` | osmontero/opencode-skills | `.agents/skills/` → `.opencode/skills/` | Failing test first, then fix pipeline bugs |
| `tdd-workflow` | archibate/dotfiles-opencode | `.agents/skills/` → `.opencode/skills/` | Strict 7-step TDD for `src/autonomous_ia/` changes |
| `anti-defensive` | archibate/dotfiles-opencode | `.agents/skills/` → `.opencode/skills/` | Fail-fast: no swallowed errors, explicit handling |
| `mistake-notebook` | archibate/dotfiles-opencode | `.agents/skills/` → `.opencode/skills/` | Records severe mistakes with solutions |
| `testing-safe-protocol` | archibate/dotfiles-opencode | `.agents/skills/` → `.opencode/skills/` | Safe tests: no side effects on network/DB/fs |
| `testing-skills` | osmontero/opencode-skills | `.agents/skills/` → `.opencode/skills/` | Ensures skills actually change behavior |
| `code-quality-metrics` | archibate/dotfiles-opencode | `.agents/skills/` → `.opencode/skills/` | Complexity, coupling, coverage on toolkit code |
| `receiving-code-review` | osmontero/opencode-skills | `.agents/skills/` → `.opencode/skills/` | Structured feedback, verify before implement |
| `writing-plans` | osmontero/opencode-skills | `.agents/skills/` → `.opencode/skills/` | Specs → ordered tasks with acceptance criteria |

### Project config (`.opencode/opencode.json`)

```json
{
  "$schema": "https://opencode.ai/config.json",
  "plugins": [
    "opencode-agent-skills"
  ],
  "skills": {
    "paths": [
      ".opencode/skills",
      "~/.config/opencode/skills"
    ]
  }
}
```

### Explicitly not used (duplicate or incompatible)

| Plugin / MCP | Reason |
|---|---|
| `@isac322/kwin-mcp-opencode` | OpenCode V1 only; duplicates KWin D-Bus + ydotool + control.py |
| `kwin-mcp` (MCP server) | Duplicates existing `gdbus` + `control.py` stack; adds network hop |
| `playwright-mcp` (MCP server) | Duplicates direct Playwright (in `pyproject.toml`); adds network hop |
| `opencode-skills-collection` | Overlaps with `opencode-agent-skills` (both do skill discovery) |
| `opencode-power-pack` | 55 generic skills; Packet Tracer / MySQL Workbench need custom skills |
| `ravinani02/opencode-agent-skills` | Private repo (auth failed); python-testing-patterns, error-handling-patterns unavailable |

Screenshots for a report go in that report folder's `figures/`. Scratch files
go in a temporary directory. Do not write scratch data into this folder.

## Decision order for a new task

Use the first option that works. Stop there.

1. **D-Bus, CLI, or app API.** Cheapest and most stable. Check
   `busctl --user list` and `gdbus introspect`.
2. **AT-SPI** (dogtail or pyatspi). Use for normal GTK/Qt apps.
3. **Playwright.** Use for web pages and Electron/CEF apps. This path also
   gives validated capture with auto-fix on a CDP port.
4. **KWin script + `control.py`.** Use only when the app exposes no tree.
   This is the slow, pixel-based fallback.

Test the running app, do not trust a label. When a CDP port answers, prefer
that path: it can validate the image and fix the app before the retake.

## Known limits (carry these risks)

- **ydotool has no absolute pointer.** `control.goto` parks the pointer, then
  moves once. Cursor detection is wrong on this compositor, so check a click by
  its effect.
- **`wtype` fails here.** The compositor has no virtual-keyboard protocol. Use
  `ydotool` for text and keys.
- **A Packet Tracer canvas has no accessibility nodes.** Its labels are not
  legible to OCR, even upscaled. Type console commands into an already-open CLI.
- **Qt needs `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1`** for AT-SPI to see it.
- **Electron and WebKit apps expose no useful AT-SPI tree.** Use the pixel path.
- **Window positions are not stable.** KDE may retile windows. The pixel
  backend refuses a coordinate click when the window moved since the last
  observation. Re-observe before the click.
- **The stop guard checks between actions.** It does not interrupt one action in
  the middle.
- **Screenshots do not show the pointer** unless you pass `-p`.
