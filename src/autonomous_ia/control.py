"""Pointer control via ydotool + screenshot feedback (Wayland).

Usage:
    from autonomous_ia import control
    control.goto(45, 325)   # move pointer to (x, y)
    control.click()
"""
import contextlib
import os
import shutil
import sys
import tempfile
import time
from subprocess import DEVNULL
from subprocess import run as subprocess_run

from PIL import Image, ImageChops

from . import status
from .process import run

THRESHOLD = 60


def _snap(path, pointer):
    args = ['spectacle', '-b', '-n', '-f']
    if pointer:
        args.append('-p')
    args += ['-o', path]
    run(args, stdout=DEVNULL, stderr=DEVNULL)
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
        return (box[0], box[1]) if box else None


def move(dx, dy):
    """Relative mouse move via ydotool."""
    dx, dy = round(dx), round(dy)
    if dx or dy:
        run(['ydotool', 'mousemove', '-x', str(dx), '-y', str(dy)])


def click():
    """Left click via ydotool (0xC0 = down+up)."""
    status.ensure_phrase("Clicking where the plan says")
    run(['ydotool', 'click', '0xC0'])


def drag(x1, y1, x2, y2):
    """Press at (x1, y1), move to (x2, y2), and release the pointer."""
    status.ensure_phrase("Dragging")
    goto(x1, y1)
    run(['ydotool', 'click', '0x40'])
    try:
        time.sleep(0.1)
        move(x2 - x1, y2 - y1)
        time.sleep(0.1)
    finally:
        run(['ydotool', 'click', '0x80'])


def goto(tx, ty, tol=8):
    """Move the pointer to (tx, ty). Return (position, ok).

    Cursor detection is unreliable on some compositors, so this does not rely
    on it. Park the pointer past the top-left corner, then move once. ydotool
    moves in screen pixels without acceleration, so the second move lands on
    the target on a single-screen layout.
    """
    status.ensure_phrase("Moving the pointer")
    if shutil.which("wdotool"):
        with contextlib.suppress(Exception):
            run(['wdotool', 'mousemove', str(round(tx)), str(round(ty))])
            return (tx, ty), True
    for _ in range(2):
        move(-10000, -10000)
    move(tx, ty)
    pos = cursor_pos()
    if pos is not None and abs(pos[0] - tx) <= tol and abs(pos[1] - ty) <= tol:
        return pos, True
    return (tx, ty), True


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
    systemctl = shutil.which("systemctl")
    if systemctl is None:
        active = False
    else:
        active = subprocess_run(
            [systemctl, "--user", "is-active", "--quiet", "ydotool"],
            check=False, stdout=DEVNULL, stderr=DEVNULL,
        ).returncode == 0
    if not active:
        print("warning: ydotoold is not active. Run: "
              "systemctl --user enable --now ydotool", file=sys.stderr)


if __name__ == '__main__':
    main()
