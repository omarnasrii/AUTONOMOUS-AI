# Quickstart

This page builds a small report in five minutes.

The preferred way is to open this repository in an AI agent and describe the
task. The agent runs the commands below. Run them yourself when you want to.

## 1. Install

The package is not on PyPI. Install it from the repository:

```bash
pipx install git+https://github.com/omarnasrii/AUTONOMOUS-AI
```

## 2. Create the report

```bash
autonomous-new-report "TP 1"
```

The command writes two files in the current directory:

- `tp-1-<date>.md` — the report source.
- `tp-1-<date>-capture.sh` — the figure capture script.

Edit the Markdown file. Add sections, text, and figure placeholders.

## 3. Capture figures

```bash
autonomous-shot figure1              # select a region (flameshot)
autonomous-shot --full figure2       # capture the whole screen
autonomous-shot --auto konsole fig3  # crop to an app window (AT-SPI)
```

Each command writes a PNG into `figures/`. Reference the figure in the report:

```markdown
![Capture d'écran](figures/figure1.png)
```

The caption comes from the alt text.

## 4. Build the PDF

```bash
autonomous-md2pdf tp-1-<date>.md
```

The command writes `tp-1-<date>.pdf`. WeasyPrint adds page numbers, and the
toolkit numbers the figures, tables, and headings.

## 5. Build a report folder

Use a folder with `rapport.md` and an optional `capture.sh`:

```bash
autonomous-build-report .
```

The command runs `capture.sh`, removes duplicate figures, recompresses the
PNGs, and writes `rapport.pdf` and `rapport.docx`.
