# build-report

Regenerate a report folder from source. Remove duplicate files.

## Usage

```bash
autonomous-build-report [dir] [--dry-run] [--quiet | --verbose]
```

The default directory is the current directory.

## Options

| Option | Effect |
|---|---|
| `--dry-run` | Print the steps and run nothing. |
| `-q`, `--quiet` | Print errors only. |
| `-v`, `--verbose` | Print each command before it runs. |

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

1. **figures** — run `capture.sh` if it is executable.
2. **dedupe** — remove exact-duplicate files. Keep one copy per unique content.
3. **recompress** — recompress every PNG with ImageMagick, without loss.
4. **build** — write `rapport.docx` (pandoc) and `rapport.pdf` (md2pdf).

## Storage rules

The command enforces three rules:

- Figures are regenerated. Never store them by hand.
- Exact duplicates are removed.
- PNGs are recompressed.

## Requires

- `pandoc` for the DOCX output.
- `ImageMagick` (`magick`) for PNG recompression.

## Legacy wrapper

```bash
./scripts/build-report .
```
