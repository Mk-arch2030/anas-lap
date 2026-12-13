#!/usr/bin/env bash
# Caption motion 6: line fades in, then the last word punches up with a cyan glow.
#   ./style-6-keyword-punch.sh "صاحبي الوحدة قتالة" out.mp4 out.jpg [frame.jpg]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
python3 "$HERE/motion.py" keyword-punch "$1" "$2" "$3" "${4:-$HERE/../assets/gradient.jpg}"
