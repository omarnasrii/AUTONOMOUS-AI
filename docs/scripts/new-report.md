# new-report

Start a compte rendu from the template.

## Usage

```bash
autonomous-new-report ["Titre du TP"]
```

The command writes two files in the current directory:

- `<slug>-<date>.md` — the report source, from the template.
- `<slug>-<date>-capture.sh` — an executable figure capture script.

The command opens both files in VS Code, a Flatpak VS Code, or `xdg-open`.

## Notes

- The slug comes from the title. Non-alphanumeric characters become `-`.
- The template sets `title` and `date` in the YAML front matter.
- The command exits with an error if the file exists.

## Legacy wrapper

```bash
./scripts/new-report "TP 1"
```
