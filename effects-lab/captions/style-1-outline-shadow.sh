#!/usr/bin/env bash
# Caption preset 1: heavy Arabic face, white fill, 4px dark outline, soft drop shadow.
#   ./style-1-outline-shadow.sh "صاحبي الوحدة قتالة" out.jpg [frame.jpg]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
python3 "$HERE/render.py" 1 "$1" "$2" "${3:-$HERE/../assets/gradient.jpg}"
