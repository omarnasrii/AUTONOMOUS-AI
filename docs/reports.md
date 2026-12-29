# Reports

`autonomous_ia` builds a styled A4 PDF and DOCX from Markdown for school TPs
(comptes rendus).

## Commands

```bash
autonomous-new-report "TP 1"         # create <slug>-<date>.md and capture.sh,
                                     # then open the editor
autonomous-md2pdf report.md out.pdf  # build an A4 PDF with WeasyPrint
autonomous-md2pdf --typst report.md  # build with Pandoc and typst
autonomous-build-report dir/         # full build into output/
autonomous-build-report dir/ --dry-run
autonomous-build-report dir/ --name rapport --output-dir out/
```

`autonomous-build-report` expects `rapport.md` in the folder. It runs
`capture.sh` when the file is executable. It removes exact duplicate figures
and updates the report links. It recompresses PNGs in place with ImageMagick.
It writes `<stem>-<timestamp>.pdf` and `.docx` into `output/`, or `<name>.pdf`
and `.docx` with `--name`. The report folder keeps only `rapport.md`,
`capture.sh`, and `figures/`.

## Report source

The template has front matter (`title`, `author`, `date`) and the sections
Objectif, Manipulations, Résultats, Difficultés, and Conclusion. Add figures
with `![alt](figures/name.png)`. Add table captions with
`{: caption="..." }`.

The builder adds `templates/logo-ensam.png` to the first page when the file
exists. The logo is not in git.

See `exemples/mockup-tp/` for a sample folder.

## Requirements

- PDF: WeasyPrint (installed with the package)
- DOCX: `pandoc`
- PNG recompress: ImageMagick `magick` or `mogrify`

## Config

`~/.config/autonomous-ia/config.yaml` sets `editor`, the command that
`autonomous-new-report` opens. Other keys are ignored.
