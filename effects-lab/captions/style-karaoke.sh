#!/usr/bin/env bash
# Caption style: karaoke. The line sits on screen dim and each word lights up on
# its own timestamp as it is sung; the last word lights cyan.
#   ./style-karaoke.sh "لو هدوا الدنيا أنا متهدش" out.mp4 out.jpg [frame.jpg]
# The demo spreads the words evenly over 3 seconds; the pipeline passes real
# per-word times from pipeline/align.py --words-out.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
python3 "$HERE/karaoke.py" "$1" "$2" "$3" "${4:-}"
