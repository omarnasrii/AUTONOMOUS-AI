#!/usr/bin/env python3
"""Automated screenshot via AT-SPI: find window, capture full screen, crop."""
import os
import subprocess
import tempfile
import time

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
    except Exception:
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
    """Main entry: find window, capture full screen, crop to window."""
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


if __name__ == '__main__':
    import sys
    if len(sys.argv) != 3:
        sys.exit("usage: shot_auto.py <app-name> <output.png>")
    find_window_and_crop(sys.argv[1], sys.argv[2])