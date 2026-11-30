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
control.click()         # left click
control.move(10, 0)     # relative move
control.cursor_pos()    # (x, y) of the pointer, or None
```

## How `goto` works

ydotool has no absolute mouse. The function uses a feedback loop:

1. Park the pointer at the top-left corner.
2. Read the pointer position from two screenshots.
3. Move by a capped delta toward the target.
4. Repeat until the pointer is within the tolerance.

The function stops after `max_iter` iterations.

## Limits

- Each step needs two screenshots. A large move is slow.
- The hotspot is the top-left corner of the pointer difference.
- `ydotoold` must run. The command prints a warning when the service is not
  active.

## Legacy wrapper

```bash
./scripts/control.py 400 300
```
