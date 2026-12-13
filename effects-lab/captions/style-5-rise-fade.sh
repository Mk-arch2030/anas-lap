#!/usr/bin/env bash
# Caption motion 5: the whole line rises 46px into place and sharpens as it fades in.
#   ./style-5-rise-fade.sh "صاحبي الوحدة قتالة" out.mp4 out.jpg [frame.jpg]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
python3 "$HERE/motion.py" rise-fade "$1" "$2" "$3" "${4:-$HERE/../assets/gradient.jpg}"
