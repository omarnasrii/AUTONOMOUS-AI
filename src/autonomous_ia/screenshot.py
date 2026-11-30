"""Take a screenshot into figures/.

Modes:
    interactive  interactive region capture (flameshot gui)
    full         full screen (spectacle)
    auto         find a window via AT-SPI, capture full screen, crop to it
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .config import Config

try:
    import dogtail.tree
    DOGTAIL = True
except ImportError:
    DOGTAIL = False

try:
    import pyatspi
    PYATSPI = True
except ImportError:
    PYATSPI = False

try:
    from PIL import Image
except ImportError:
    Image = None


def find_window_dogtail(app_name):
    """Return (x, y, w, h) of the first matching window via dogtail."""
    root = dogtail.tree.root
    try:
        app = root.application(app_name)
    except Exception:  # noqa: BLE001 - dogtail raises several lookup errors
        return None
    for window in app:
        if window.roleName == 'frame' or 'window' in window.roleName.lower():
            ext = window.get_extents()
            return ext.x, ext.y, ext.width, ext.height
    return None


def find_window_pyatspi(app_name):
    """Return (x, y, w, h) of the first matching window via pyatspi."""
    desktop = pyatspi.Registry.getDesktop(0)
    for app in desktop:
        if app_name.lower() in (app.name or '').lower():
            for child in app:
                if child.getRoleName() in ('frame', 'window'):
                    ext = child.get_extents(pyatspi.DESKTOP_COORDS)
                    return ext.x, ext.y, ext.width, ext.height
    return None


def find_window(app_name):
    """Try dogtail first, then pyatspi."""
    if DOGTAIL:
        rect = find_window_dogtail(app_name)
        if rect:
            return rect
    if PYATSPI:
        rect = find_window_pyatspi(app_name)
        if rect:
            return rect
    return None


def capture_fullscreen(output_path):
    """Capture full screen using spectacle."""
    env = os.environ.copy()
    env['QT_QPA_PLATFORM'] = 'wayland'
    subprocess.run(
        ['spectacle', '-b', '-n', '-f', '-o', output_path],
        env=env,
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(0.3)  # let file write


def crop_image(src, dst, x, y, w, h):
    """Crop image to rectangle."""
    if Image is None:
        raise RuntimeError("Pillow not installed")
    with Image.open(src) as im:
        cropped = im.crop((x, y, x + w, y + h))
        cropped.save(dst)


def find_window_and_crop(app_name, output_path):
    """Find window, capture full screen, crop to window."""
    rect = find_window(app_name)
    if not rect:
        msg = f"Window not found for app: {app_name}"
        if not os.environ.get('QT_LINUX_ACCESSIBILITY_ALWAYS_ON'):
            msg += "\nHint: Qt apps need QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 (see TOOLKIT.md)"
        raise RuntimeError(msg)
    x, y, w, h = rect
    print(f"Found window at ({x}, {y}) size {w}x{h}")

    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
        full_path = tmp.name

    try:
        capture_fullscreen(full_path)
        crop_image(full_path, output_path, x, y, w, h)
        print(f"Saved cropped screenshot to {output_path}")
    finally:
        if os.path.exists(full_path):
            os.unlink(full_path)


def shot(name, mode, app_name=None, out_dir="figures"):
    """Capture a screenshot. Return the output path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = name or f"fig-{time.strftime('%Y%m%d-%H%M%S')}"
    out = out_dir / f"{name}.png"

    if mode == "auto":
        if not app_name:
            sys.exit("shot --auto: missing <app-name>")
        find_window_and_crop(app_name, str(out))
    elif mode == "full":
        env = os.environ.copy()
        env['QT_QPA_PLATFORM'] = 'wayland'
        subprocess.run(['spectacle', '-b', '-n', '-f', '-o', str(out)], env=env, check=False)
    else:
        subprocess.run(['flameshot', 'gui', '-p', str(out)], check=False)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(prog="shot", description=__doc__.splitlines()[0])
    parser.add_argument("name", nargs="?", help="output file stem (default: fig-<timestamp>)")
    parser.add_argument("--full", action="store_true", help="full screen (spectacle)")
    parser.add_argument("--auto", metavar="APP", help="crop to an app window via AT-SPI")
    parser.add_argument("--dir", default=None,
                        help="output directory (default: config figures_dir)")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    mode = "auto" if args.auto else "full" if args.full else "interactive"
    shot(args.name, mode, args.auto, args.dir or Config.load().figures_dir)


if __name__ == '__main__':
    main()
