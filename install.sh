#!/usr/bin/env bash
set -euo pipefail

if command -v dnf >/dev/null; then
    PKG="dnf install -y"
    DEPS="spectacle wl-clipboard pandoc ImageMagick python3-pillow python3-markdown dbus-python python3-gobject"
elif command -v apt >/dev/null; then
    PKG="apt install -y"
    DEPS="spectacle wl-clipboard pandoc imagemagick python3-pil python3-markdown python3-dbus python3-gi"
elif command -v pacman >/dev/null; then
    PKG="pacman -S --noconfirm"
    DEPS="spectacle wl-clipboard pandoc imagemagick python-pillow python-markdown python-dbus python-gobject"
else
    echo "Unsupported distro. Install deps manually." >&2
    exit 1
fi

echo "Installing system dependencies..."
sudo $PKG $DEPS

echo "Installing Python package..."
if command -v pipx >/dev/null; then
    pipx install .
else
    pip install --user -e ".[desktop]"
fi

echo "Done. Restart shell or run: source ~/.bashrc"
