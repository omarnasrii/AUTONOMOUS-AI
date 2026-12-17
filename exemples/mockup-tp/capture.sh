#!/usr/bin/env bash
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
S="$(cd "$here/../.." && pwd)/scripts"
cd "$here"
export PYTHONDONTWRITEBYTECODE=1
mkdir -p figures
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

"$S/code2img" sousreseau.py figures/code-sousreseau.png

python3 sousreseau.py > "$tmp/r1.txt"
"$S/term2img" "$tmp/r1.txt" figures/resultat-26.png "python3 sousreseau.py"

python3 -c "
import sys; sys.path.insert(0, '.')
from sousreseau import informations
for k, v in informations('192.168.10.37/30').items():
    print(f'{k:16} : {v}')
" > "$tmp/r2.txt"
"$S/term2img" "$tmp/r2.txt" figures/resultat-30.png \
    "informations('192.168.10.37/30')"

echo "  figures regenerated in figures/"
