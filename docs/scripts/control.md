# control

Move the pointer and click on Wayland, with screenshot feedback.

## Usage

```bash
autonomous-control <x> <y>
```

The command parks the pointer, moves to `(x, y)`, and clicks.

## Library

```python
from autonomous_ia import control

control.goto(45, 325)   # move to absolute coordinates
```

`control.goto` uses `wdotool mousemove X Y` when `wdotool` is on `PATH`.
Otherwise it parks the pointer with ydotool, then moves once.

```python
control.click()         # left click
control.move(10, 0)     # relative move
control.cursor_pos()    # (x, y) of the pointer, or None
```

## How `goto` works

ydotool has no absolute mouse. Cursor detection is also unreliable on this
compositor: it returns a fixed screen row, so a feedback loop cannot converge.

`goto` therefore:

1. Parks the pointer past the top-left corner, twice.
2. Moves once by the target coordinates in screen pixels.

ydotool moves 1:1 with no acceleration, so one move lands on target. Verify a
click by its effect, not by the cursor.

## Limits

- `cursor_pos()` is unreliable here. Do not trust its result.
- `ydotoold` must run. The command prints a warning when the service is not
  active.
- A second screen changes the pixel mapping. Re-check the target on a multi-head
  layout.

## Legacy wrapper

```bash
./scripts/control.py 400 300
```
