"""Convert a Markdown file to a styled A4 PDF with page numbers.

Usage:  md2pdf input.md [output.pdf]

Engines, in order of preference:
  1. WeasyPrint  (pip install weasyprint)  -> full CSS paged media
  2. wkhtmltopdf (dnf install wkhtmltopdf) -> fallback, no page numbers

Relative image paths resolve against the input file's folder.
"""
import os
import re
import subprocess
import sys
import tempfile

import markdown

CSS = """
@page {
  size: A4;
  margin: 20mm 16mm 18mm 16mm;
  @bottom-center {
    content: counter(page) " / " counter(pages);
    font-size: 8pt; color: #666;
  }
}
@page :first { @bottom-center { content: ""; } }

/* Auto-numbering counters */
body { counter-reset: h2 figure table; }
h2 { counter-reset: h3; counter-increment: h2; }
h2::before { content: counter(h2) ". "; }
h3 { counter-increment: h3; }
h3::before { content: counter(h2) "." counter(h3) " "; }

figure { counter-increment: figure; margin: 1em 0; text-align: center; }
figcaption { font-size: 9.5pt; color: #555; margin-top: 0.3em; }
figcaption::before { content: "Figure " counter(figure) " — "; font-weight: bold; }

table { counter-increment: table; border-collapse: collapse; width: 100%; margin: .6em 0; }
caption { font-size: 9.5pt; color: #555; margin-bottom: 0.3em; text-align: left; }
caption::before { content: "Table " counter(table) " — "; font-weight: bold; }

body { font-family: 'DejaVu Sans','Liberation Sans',sans-serif;
       font-size: 11pt; line-height: 1.45; color: #111; }
h1 { font-size: 20pt; border-bottom: 2px solid #333; padding-bottom: 4px; }
h1.doctitle { font-size: 22pt; margin-bottom: 2px; }
p.docmeta { color: #555; margin: 0 0 1.2em; font-size: 10.5pt; }
h2 { font-size: 15pt; margin-top: 1.2em; border-bottom: 1px solid #ccc; }
h3 { font-size: 12.5pt; }
code { font-family: 'DejaVu Sans Mono',monospace; font-size: 9.5pt;
       background: #f4f4f4; padding: 1px 3px; border-radius: 3px; }
pre { background: #f6f8fa; border: 1px solid #ddd; border-radius: 4px;
      padding: 8px; white-space: pre-wrap; word-wrap: break-word;
      break-inside: avoid; }
pre code { background: none; padding: 0; }
th, td { border: 1px solid #bbb; padding: 5px 8px; text-align: left; }
th { background: #eee; }
img { max-width: 100%; }
blockquote { border-left: 3px solid #999; margin-left: 0; padding-left: 10px; color: #444; }
"""


def build_html(src):
    with open(src, encoding='utf-8') as f:
        text = f.read()
    md = markdown.Markdown(
        extensions=['extra', 'tables', 'fenced_code', 'toc', 'sane_lists',
                    'attr_list', 'meta'],
    )
    body = md.convert(text)
    meta = md.Meta or {}

    # Post-process: wrap standalone images in <figure>/<figcaption>
    def _wrap_img(m):
        attrs = m.group(1)
        alt_match = re.search(r'alt="([^"]*)"', attrs)
        src_match = re.search(r'src="([^"]*)"', attrs)
        caption = alt_match.group(1) if alt_match else (src_match.group(1).split("/")[-1] if src_match else "image")
        return f'<figure><img {attrs}><figcaption>{caption}</figcaption></figure>'

    body = re.sub(r'<p><img\s+([^>]*)/?></p>', _wrap_img, body)

    # Post-process: add caption to tables from special syntax
    # Pattern: <table>...</table>\n<p>{: caption="..." }</p> -> <table><caption>...</caption>...</table>
    body = re.sub(
        r'(<table[^>]*>)(.*?)</table>\s*<p>\{: caption="([^"]*)" \}</p>',
        r'\1\2<caption>\3</caption></table>',
        body,
        flags=re.DOTALL
    )

    def get(key):
        return (meta.get(key) or [''])[0].strip()

    title, author, date = get('title'), get('author'), get('date')
    head = f"<h1 class='doctitle'>{title}</h1>" if title else ""
    sub = " — ".join(x for x in (author, date) if x)
    if sub:
        head += f"<p class='docmeta'>{sub}</p>"
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'>"
            f"<style>{CSS}</style></head><body>{head}{body}</body></html>")


def convert(src, out):
    doc = build_html(src)
    base = os.path.dirname(os.path.abspath(src))
    try:
        from weasyprint import HTML
    except ImportError:
        HTML = None

    if HTML is not None:
        HTML(string=doc, base_url=base).write_pdf(out)
        return "weasyprint"

    fd, tmp = tempfile.mkstemp(suffix='.html')
    os.close(fd)
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(doc)
    try:
        subprocess.run(['wkhtmltopdf', '--enable-local-file-access', '--quiet',
                        tmp, out], check=True)
    finally:
        os.unlink(tmp)
    return "wkhtmltopdf"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        sys.exit("usage: md2pdf input.md [output.pdf]")
    src = argv[0]
    if not os.path.isfile(src):
        sys.exit(f"md2pdf: no such file: {src}")
    out = argv[1] if len(argv) > 1 else os.path.splitext(src)[0] + '.pdf'
    engine = convert(src, out)
    print(f"wrote {out}  (engine: {engine})")


if __name__ == '__main__':
    main()
