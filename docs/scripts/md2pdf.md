# md2pdf

Convert a Markdown file to a styled A4 PDF.

## Usage

```bash
autonomous-md2pdf input.md [output.pdf]
```

The default output is the input path with a `.pdf` extension.

## Engines

The command uses the first engine that is available:

1. **WeasyPrint** — full CSS paged media. It adds page numbers.
2. **wkhtmltopdf** — fallback. No page numbers.

## Numbering

The stylesheet numbers headings, figures, and tables automatically.

- `h2` and `h3` get a section number.
- An image in its own paragraph becomes a `figure` with a caption from the alt text.
- A table caption comes from a line that follows the table:

```markdown
| A | B |
|---|---|
| 1 | 2 |

{: caption="Résultats des tests" }
```

The blank line before `{: caption=... }` is required. Without it, Markdown reads
the line as a table row.

## Images

Relative image paths resolve against the input file folder.

## Legacy wrapper

```bash
./scripts/md2pdf report.md
```
