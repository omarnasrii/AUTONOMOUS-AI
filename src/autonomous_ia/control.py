"""Pointer control via ydotool + screenshot feedback (Wayland).

Usage:
    from autonomous_ia import control
    control.goto(45, 325)   # move pointer to (x, y)
    control.click()
"""
import os
import subprocess
import sys
import tempfile
import time

from PIL import Image, ImageChops

from .process import run

# Sum of the three channel differences. Must stay below 255, because
# ImageChops.add clamps 8-bit values at 255.
THRESHOLD = 60


def _snap(path, pointer):
    args = ['spectacle', '-b', '-n', '-f']
    if pointer:
        args.append('-p')
    args += ['-o', path]
    run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.5)


def cursor_pos():
    """Return (x, y) of pointer hotspot, or None if not found."""
    with tempfile.TemporaryDirectory() as tmpdir:
        a_path = os.path.join(tmpdir, '_a.png')
        b_path = os.path.join(tmpdir, '_b.png')
        _snap(a_path, False)
        _snap(b_path, True)
        with Image.open(a_path) as a, Image.open(b_path) as b:
            diff = ImageChops.difference(a.convert('RGB'), b.convert('RGB'))
        red, green, blue = diff.split()
        total = ImageChops.add(ImageChops.add(red, green), blue)
        mask = total.point(lambda value: 255 if value > THRESHOLD else 0)
        if mask.histogram()[255] < 6:
            return None
        box = mask.getbbox()
        return (box[0], box[1]) if box else None  # arrow hotspot


def move(dx, dy):
    """Relative mouse move via ydotool."""
    dx, dy = round(dx), round(dy)
    if dx or dy:
        run(['ydotool', 'mousemove', '-x', str(dx), '-y', str(dy)])


def click():
    """Left click via ydotool (0xC0 = down+up)."""
    run(['ydotool', 'click', '0xC0'])


def goto(tx, ty, cap=120, tol=8, max_iter=25):
    """Move pointer to (tx, ty) using feedback loop. Returns (pos, ok)."""
    # Park at top-left
    for _ in range(25):
        move(-1500, -1500)
    time.sleep(0.3)

    pos = cursor_pos() or (0, 0)
    for _ in range(max_iter):
        dx, dy = tx - pos[0], ty - pos[1]
        if abs(dx) <= tol and abs(dy) <= tol:
            return pos, True
        move(max(-cap, min(cap, dx)), max(-cap, min(cap, dy)))
        time.sleep(0.2)
        new_pos = cursor_pos()
        if new_pos:
            pos = new_pos
    return pos, False


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        sys.exit("usage: control.py <x> <y>")
    check_ydotoold()
    x, y = int(argv[0]), int(argv[1])
    print(f"Moving to ({x}, {y})...")
    final, ok = goto(x, y)
    print(f"Arrived at {final}")
    if not ok:
        print("Failed to converge on target", file=sys.stderr)
        sys.exit(1)
    click()
    print("Clicked")


def check_ydotoold():
    """Warn when the ydotoold user service is not active."""
    try:
        active = subprocess.run(
            ["systemctl", "--user", "is-active", "--quiet", "ydotool"],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ).returncode == 0
    except FileNotFoundError:
        active = False
    if not active:
        print("warning: ydotoold is not active. Run: "
              "systemctl --user enable --now ydotool", file=sys.stderr)


if __name__ == '__main__':
    main()
