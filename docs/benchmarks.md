# GUI task suite and benchmark

The benchmark runs real GUI tasks through the toolkit and reports a success
rate per task. Each task starts its own app, drives it, verifies the result,
and closes the app in `finally`.

## Tasks

| Task | App | What it checks |
|---|---|---|
| `chromium_cdp` | Headless Chromium | CDP observe, click, type, DOM text, client screenshot |
| `gtk_atspi` | GTK smoke app | AT-SPI click, label change, window capture, OCR check |
| `mysql_workbench_cdp` | MySQL Workbench | CDP open and screenshot check (opt-in) |

`mysql_workbench_cdp` runs only when `AUTONOMOUS_IA_BENCH_REAL=1` is set.
Tasks that need a display, a missing app, or a missing tool report `skipped`.

## Run

```bash
python3 benchmarks/run.py
python3 benchmarks/run.py --runs 5 --task gtk_atspi --task chromium_cdp
python3 benchmarks/run.py --json /tmp/benchmark.json
```

The runner prints one JSON line per task and returns exit code 1 when an
available task is below `--min-rate` (default `0.8`). Use `--work-dir` to keep
the captured figures.

## Success-rate tests

`tests/test_gui_success_rate.py` runs each available real task once and asserts
success. It skips a task when its prerequisites are missing, so CI without a
display still passes.

Skipped: no automatic deletion of benchmark artifacts. Use a temporary
`--work-dir` or delete it after the run.
