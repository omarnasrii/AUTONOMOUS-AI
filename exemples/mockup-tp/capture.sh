#!/usr/bin/env bash
# capture.sh - regenerate every figure in figures/ from source.
# Run by scripts/build-report, or alone to refresh figures only.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
S="$(cd "$here/../.." && pwd)/scripts"
cd "$here"
export PYTHONDONTWRITEBYTECODE=1   # no __pycache__ artifacts
mkdir -p figures
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# Figure 1: the source code
"$S/code2img" sousreseau.py figures/code-sousreseau.png

# Figure 2: result for a /26 mask
python3 sousreseau.py > "$tmp/r1.txt"
"$S/term2img" "$tmp/r1.txt" figures/resultat-26.png "python3 sousreseau.py"

# Figure 3: result for a /30 mask
python3 -c "
import sys; sys.path.insert(0, '.')
from sousreseau import informations
for k, v in informations('192.168.10.37/30').items():
    print(f'{k:16} : {v}')
" > "$tmp/r2.txt"
"$S/term2img" "$tmp/r2.txt" figures/resultat-30.png \
    "informations('192.168.10.37/30')"

echo "  figures regenerated in figures/"
