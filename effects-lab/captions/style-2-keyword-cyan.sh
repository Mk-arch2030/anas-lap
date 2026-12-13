#!/usr/bin/env bash
# Caption preset 2: same heavy face, last word in cyan, rest white.
#   ./style-2-keyword-cyan.sh "صاحبي الوحدة قتالة" out.jpg [frame.jpg]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
python3 "$HERE/render.py" 2 "$1" "$2" "${3:-$HERE/../assets/gradient.jpg}"
