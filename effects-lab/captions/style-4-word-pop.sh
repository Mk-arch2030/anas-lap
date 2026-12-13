#!/usr/bin/env bash
# Caption motion 4: words land one at a time, right to left, each with a small pop.
#   ./style-4-word-pop.sh "صاحبي الوحدة قتالة" out.mp4 out.jpg [frame.jpg]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
python3 "$HERE/motion.py" word-pop "$1" "$2" "$3" "${4:-$HERE/../assets/gradient.jpg}"
