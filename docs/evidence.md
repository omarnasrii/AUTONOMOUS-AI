# Evidence and report lint

Every figure in a report must carry a passing evidence record. A record states
where the figure came from and what checks it passed. The report gate reads the
records and stops when a figure in `rapport.md` has no record.

## Record file

`figures/<name>.evidence.json` holds one record. `autonomous-run-tp` collects
the records into `evidence.jsonl` in the report folder.

```json
{
  "figure": "04-mls1-04",
  "source": "live",
  "app": "packet-tracer",
  "window": "PacketTracer",
  "captured_at": "2026-12-03T15:33:07Z",
  "sha256": "...",
  "width": 1280,
  "height": 720,
  "checks": [
    {"kind": "file_valid", "passed": true},
    {"kind": "not_blank", "passed": true},
    {"kind": "no_error_phrase", "passed": true}
  ],
  "verdict": "pass",
  "reasons": []
}
```

## Sources

| Source | Meaning | Allowed as proof |
|---|---|---|
| `live` | A real capture of the running app. | Yes |
| `diagram` | A drawing of the topology. | Yes, with the caption "Schéma". |
| `synthetic` | A test fixture. | No. The build stops. |

## Checks

The verifier is deterministic. It checks file validity, image size, a blank or
flat frame, the window title, expected text, and error phrases in English and
French. When the backend gives the app's own text (CDP and AT-SPI do), text
checks use that text and skip OCR. Otherwise OCR is required. A missing OCR tool
is a failure, not a pass. The visual regression check needs `scikit-image`. A
missing package is also a failure. The `window_title` assertion uses the real
window title from the backend.

The CDP error check also treats an OCR failure or low confidence as an error.
It does not return an empty error list on a failed OCR call.

## Strict capture

`autonomous-shot --validate` stops when validation fails. The image stays on
disk only with `--best-effort`, and the record then says `fail`. A native app
can get one AT-SPI fix before a retake. The fix clicks an allowlist button
inside a dialog or alert window only.

## Optional vision check

The deterministic checks decide. A vision model is opt-in and can only add a
failure.

```bash
AUTONOMOUS_IA_VISION=1
VISION_API_URL=https://provider.example/v1
VISION_API_KEY=...
VISION_MODEL=...
```

Rules:

- A deterministic failure is never overridden.
- The answer is cached by image hash.
- A call budget caps a run (default 20).
- A malformed answer changes nothing.
- A provider error changes nothing. The capture continues. Error text is
  redacted before it is shown.
- Low-confidence OCR adds a second transcript. Set
  `VISION_OCR_MIN_CONFIDENCE` to change the trigger (default `0.5`).
- OCR results are cached by image hash in `~/.cache/autonomous-ia/ocr`. Set
  `AUTONOMOUS_IA_OCR_CACHE` to change the folder.

## Report lint

`build-report` lints the source before rendering. The evidence gate reads
`evidence.jsonl`. When that file is absent, it reads the
`figures/*.evidence.json` sidecars. A duplicate figure is removed, and report
links move to the kept copy. A figure that `rapport.md` links to needs a passing
record with a matching hash. The build stops when a record is missing or does
not match the figure.

| Mode | Effect |
|---|---|
| `warn` (default) | Print the violations. Build the report. |
| `strict` | Stop the build on the first violation set. |
| `off` | Skip the lint. |

```bash
AUTONOMOUS_IA_LINT=strict autonomous-build-report tps/tp3
```

The lint rejects:

- machine detail (home paths, temporary paths, local addresses, display names)
- tool and automation terms (the browser engine, the automation library, the
  container runtime)
- placeholder text and empty table rows
- a figure file that is missing, or a figure without a caption
- a missing author, group, or module in the front matter

A per-TP allowlist can accept a word in context. Keep the reason in a comment
next to the entry.
