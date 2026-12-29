# Reports

`autonomous_ia` builds a styled A4 PDF and DOCX from Markdown.

## Commands

```bash
autonomous-new-report "TP 1"         # create <slug>-<date>.md and capture.sh
autonomous-md2pdf report.md out.pdf  # build an A4 PDF with WeasyPrint
autonomous-build-report dir/         # run capture.sh, dedupe, recompress, build
```

`autonomous-build-report` writes to `output/`. The report folder keeps only
`rapport.md`, `capture.sh`, and `figures/`.

## Rules

- Put input files in `input/` and do not modify them.
- Put generated files in `output/`.
- The builder removes exact duplicate figures and updates the report links.
- The builder recompresses PNGs in place with ImageMagick.
- The builder adds `templates/logo-ensam.png` to the first page when the file
  exists. The logo is not in git.
- DOCX needs `pandoc`. PDF uses WeasyPrint.

## Config

`~/.config/autonomous-ia/config.yaml` sets `figures_dir` and `editor`.
