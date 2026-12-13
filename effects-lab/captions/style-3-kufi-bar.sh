#!/usr/bin/env bash
# Caption preset 3: Noto Kufi Arabic Black, tracking tightened, cyan accent bar under the line.
#   ./style-3-kufi-bar.sh "صاحبي الوحدة قتالة" out.jpg [frame.jpg]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
python3 "$HERE/render.py" 3 "$1" "$2" "${3:-$HERE/../assets/gradient.jpg}"
