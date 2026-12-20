#!/usr/bin/env bash
# Caption preset 7: RTL-safe. The line is drawn by us (HarfBuzz + FriBidi through
# Pillow's raqm), not by a subtitle renderer, so the Arabic word order cannot come
# out reversed. Works for a still, a burned clip, or a PNG layer.
#   ./style-7-rtl-safe.sh "وأياك تقول ما خلاص الوقت فات" out.jpg [frame.jpg] [keyword]
#   ./style-7-rtl-safe.sh "وأياك تقول ما خلاص الوقت فات" out.mp4 [frame.jpg] [keyword]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ARGS=("$1" --out "$2" --frame "${3:-$HERE/../assets/gradient.jpg}")
if [ "${4:-}" != "" ]; then ARGS+=(--keyword "$4"); fi
python3 "$HERE/rtl_caption.py" "${ARGS[@]}"
