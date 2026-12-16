# build-report

Regenerate a report folder from source. Remove duplicate files.

## Usage

```bash
autonomous-build-report [dir] [--dry-run] [--quiet | --verbose] [--output-dir DIR] [--name STEM]
```

The default directory is the current directory.

## Options

| Option | Effect |
|---|---|
| `--dry-run` | Print the steps and run nothing. |
| `-q`, `--quiet` | Print errors only. |
| `-v`, `--verbose` | Print each command before it runs. |
| `--output-dir` | Output directory for PDF/DOCX (default: `./output/`). |
| `--name` | One file per report, replaced each run: `<STEM>.pdf` and `<STEM>.docx`. Without it, `<source-stem>-<timestamp>`. |

`autonomous-run-tp` passes `--name <title-slug>`, so each TP keeps one report
named after its title.

If a required tool is missing, the command stops with a clear message. It
names the tool and tells you to install it.

## Folder convention

```
my-report/
├── rapport.md     report source (required)
├── capture.sh     optional: regenerates everything in figures/
└── figures/       regenerated figures
```

## Steps

1. **lint** — check the report source for machine detail, tool terms, and
   placeholders. It runs first.
2. **figures** — run `capture.sh` if it is executable.
3. **dedupe** — remove exact-duplicate files and rewrite report links to the
   kept copy.
4. **recompress** — recompress every PNG with ImageMagick, without loss.
5. **evidence** — before the build, reject a failed record from
   `evidence.jsonl`. When `evidence.jsonl` does not exist, read the
   `figures/*.evidence.json` sidecars instead.
6. **build** — write `rapport.docx` (pandoc) and `rapport.pdf` (md2pdf).
   When the local ENSAM logo file exists, both files start with it on the first
   page.
7. **cleanup** — remove generated PDF/DOCX from source directory (storage rule).
   Cleanup also runs when the PDF step fails.

The lint mode comes from `AUTONOMOUS_IA_LINT`: `warn` (default) prints the
problems and builds, `strict` stops the build, `off` skips the check. See
[Evidence and lint](../evidence.md).

## Storage rules

The command enforces three rules:

- Figures are regenerated. Never store them by hand.
- Exact duplicates are removed and links point to the kept file.
- PNGs are recompressed.

**Generated documents (PDF, DOCX) go in `output/` — never in the report folder or project root.**

The built PDF carries no producer name, so the file looks hand-made.

## Requires

- `pandoc` for the DOCX output.
- `ImageMagick` (`magick` or `mogrify`) for PNG recompression.

