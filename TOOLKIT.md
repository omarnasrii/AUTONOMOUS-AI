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
Example: the user says "new report for TP 3", and the agent runs
`./scripts/new-report "TP 3"`.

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
| wtype | 0.4 | `/usr/bin/wtype` |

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

Relative moves need feedback to land on a target. Use the helper in
[Pointer control helper](#pointer-control-helper) below.

**wtype** is the Wayland-native text tool. Prefer it for text.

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

#### Markdown to PDF: `scripts/md2pdf`

The script converts a Markdown file to a styled A4 PDF. It uses WeasyPrint when
present and falls back to wkhtmltopdf. It reads YAML front matter for the title,
author, and date.

```bash
cd ~/AUTONOMOUS_IA
cp src/autonomous_ia/templates/report.md tp1-reseaux.md
$EDITOR tp1-reseaux.md
./scripts/md2pdf tp1-reseaux.md            # writes tp1-reseaux.pdf
./scripts/md2pdf in.md out.pdf             # explicit output path
```

Add `scripts/` to `PATH` to call `md2pdf` from anywhere:

```bash
echo 'export PATH="$HOME/AUTONOMOUS_IA/scripts:$PATH"' >> ~/.bashrc
```

Output features: A4 page size, 20/16 mm margins, page numbers (`2 / 2`), styled
tables, code blocks, and blockquotes. Relative image paths resolve against the
input folder. Keep figures in `figures/`.

#### pandoc (other formats)

Use pandoc for formats that `md2pdf` does not produce.

```bash
pandoc report.md -o report.docx                          # Word
pandoc report.md -o report.epub                          # EPUB
pandoc report.md -o report.tex                           # LaTeX
pandoc report.md -s -o report.html                       # standalone HTML
pandoc report.md -o report.pdf --pdf-engine=weasyprint   # PDF
```

For a styled PDF, prefer `./scripts/md2pdf`. It applies the report CSS.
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

`ydotool` has no absolute move. This helper moves in relative steps and measures
the result, then corrects until on target. Save as `control.py`.

It measures the pointer by diffing a pointer-less screenshot against one that
includes the pointer. Save the two shots in a writable temp dir.

```python
import os, subprocess, time
from PIL import Image, ImageChops

os.environ['QT_QPA_PLATFORM'] = 'wayland'
_A = '/tmp/opencode/_a.png'
_B = '/tmp/opencode/_b.png'

def _snap(path, pointer):
    args = ['spectacle', '-b', '-n', '-f']
    if pointer:
        args.append('-p')
    args += ['-o', path]
    subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.5)

def cursor_pos():
    _snap(_A, False); _snap(_B, True)
    with Image.open(_A) as a, Image.open(_B) as b:
        diff = ImageChops.difference(a.convert('RGB'), b.convert('RGB'))
    red, green, blue = diff.split()
    total = ImageChops.add(ImageChops.add(red, green), blue)
    mask = total.point(lambda v: 255 if v > 60 else 0)   # keep 60 below 255
    if mask.histogram()[255] < 6:
        return None
    box = mask.getbbox()
    return (box[0], box[1]) if box else None      # arrow hotspot

def move(dx, dy):
    dx, dy = int(round(dx)), int(round(dy))
    if dx or dy:
        subprocess.run(['ydotool', 'mousemove', '-x', str(dx), '-y', str(dy)])

def click():
    subprocess.run(['ydotool', 'click', '0xC0'])

def goto(tx, ty, cap=120, tol=8, max_iter=25):
    for _ in range(25):
        move(-1500, -1500)                    # park at top-left
    time.sleep(0.3)
    pos = cursor_pos() or (0, 0)
    for _ in range(max_iter):
        dx, dy = tx - pos[0], ty - pos[1]
        if abs(dx) <= tol and abs(dy) <= tol:
            return pos
        move(max(-cap, min(cap, dx)), max(-cap, min(cap, dy)))
        time.sleep(0.2)
        pos = cursor_pos() or pos
    return pos
```

Usage:

```python
import control
control.goto(45, 325)   # move pointer to Library icon
control.click()
```

Requires `Pillow` (installed).

## Folder layout

| Path | Contents |
|---|---|
| `TOOLKIT.md` | This reference file. |
| `scripts/md2pdf` | Markdown to PDF converter (A4, page numbers). |
| `scripts/build-report` | Rebuild a report folder from source. Enforces the storage rules. |
| `scripts/code2img` | Source file to syntax-highlighted PNG. |
| `scripts/term2img` | Captured output to terminal-style PNG. |
| `scripts/new-report` | Start a report from the template. |
| `scripts/shot` | Screenshot into `figures/`. |
| `src/autonomous_ia/templates/report.md` | Compte-rendu template. |
| `exemples/` | Worked examples. |
| `figures/` | Screenshots for reports. |
| `.vscode/` | Editor tasks and snippets. |

## Storage rules

Every report folder follows these rules. `scripts/build-report` enforces them.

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
scripts/build-report exemples/mockup-tp
```

The script runs `capture.sh`, removes duplicate figures, recompresses the PNGs,
then builds `rapport.docx` and `rapport.pdf`.

### Measured result

The mockup went from 3.3 MB to 420 KB (about 8 times smaller) with no quality
loss. The code image alone went from 1563 KB to 76 KB.

## Fast workflow

The agent runs these steps on request. A TP takes seconds.
The user only asks. For example: "start a report for TP 3".

### 1. Start a report

```bash
cd ~/AUTONOMOUS_IA
./scripts/new-report "TP 3 - VLAN"
# -> tp-3-vlan-2026-11-30.md, opened in VS Code, title and date filled
```

### 2. Capture proofs

```bash
./scripts/shot                 # flameshot, saves figures/fig-<timestamp>.png
./scripts/shot vlan-trunk      # explicit name
```

### 3. Build the PDF

```bash
./scripts/md2pdf tp-3-vlan-2026-11-30.md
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
| `Meta+R` | `bash -c 'cd ~/AUTONOMOUS_IA && ./scripts/new-report'` | New report |
| `Print` | `~/AUTONOMOUS_IA/scripts/shot` | Screenshot to `figures/` |
| `Meta+P` | `bash -lc 'cd ~/AUTONOMOUS_IA && ./scripts/md2pdf "$(ls -t *.md \| head -1)"'` | Build newest report |

### The whole chain

```bash
cd ~/AUTONOMOUS_IA
./scripts/new-report "TP 3 - VLAN"          # 1. start
./scripts/shot vlan-topology                # 2. capture each proof
./scripts/md2pdf tp-3-vlan-2026-11-30.md    # 3. build the PDF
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

Screenshots and scratch files go in `/tmp/opencode`. That path is pre-approved.
Do not write scratch data into this folder.

## Decision order for a new task

Use the first option that works. Stop there.

1. **D-Bus, CLI, or app API.** Cheapest and most stable. Check
   `busctl --user list` and `gdbus introspect`.
2. **AT-SPI** (dogtail or pyatspi). Use for normal GTK/Qt apps.
3. **Playwright.** Use for web pages and Electron/CEF apps.
4. **KWin script + `control.py`.** Use only when the app exposes no tree.
   This is the slow, pixel-based fallback.

## Known limits (carry these risks)

- **ydotool has no absolute pointer.** Always use the feedback helper.
- **Qt needs `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1`** for AT-SPI to see it.
- **Electron and WebKit apps expose no useful AT-SPI tree.** Use the pixel path.
- **Window positions are not stable.** KDE may retile windows. Re-detect the
  target before every click, or maximize the window first.
- **Screenshots do not show the pointer** unless you pass `-p`.
