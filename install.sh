#!/usr/bin/env bash
# install.sh - install system deps + Python package.
set -euo pipefail

if command -v dnf >/dev/null; then
    PKG="dnf install -y"
    DEPS="ydotool flameshot spectacle pandoc ImageMagick okular python3-pillow python3-numpy python3-markdown"
elif command -v apt >/dev/null; then
    PKG="apt install -y"
    DEPS="ydotool flameshot spectacle pandoc imagemagick okular python3-pil python3-numpy python3-markdown"
elif command -v pacman >/dev/null; then
    PKG="pacman -S --noconfirm"
    DEPS="ydotool flameshot spectacle pandoc imagemagick okular python-pillow python-numpy python-markdown"
else
    echo "Unsupported distro. Install deps manually." >&2
    exit 1
fi

echo "Installing system dependencies..."
sudo $PKG $DEPS

echo "Enabling ydotool user service..."
systemctl --user enable --now ydotool

echo "Setting QT accessibility..."
mkdir -p ~/.config/environment.d
echo 'QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1' > ~/.config/environment.d/a11y.conf

echo "Installing Python package..."
if command -v pipx >/dev/null; then
    pipx install .
else
    pip install --user -e .
fi

echo "Done. Restart shell or run: source ~/.bashrc"
