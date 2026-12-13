#!/usr/bin/env bash
# Neon perimeter frame that draws itself on (top+bottom bars snap in, then the
# sides close the rectangle over ~0.75s) and then stays. Runs on any still.
#   ./effect.sh IN.jpg OUT.mp4 [SECONDS]
set -euo pipefail
IN="$1"; OUT="$2"; DUR="${3:-3}"
HERE="$(cd "$(dirname "$0")" && pwd)"
TMP="$(mktemp -d)"
python3 "$HERE/border.py" "$TMP"
ffmpeg -hide_banner -v error -y \
  -loop 1 -framerate 30 -t "$DUR" -i "$IN" \
  -loop 1 -framerate 30 -t "$DUR" -i "$TMP/border_static.png" \
  -framerate 30 -i "$TMP/anim/%03d.png" \
  -filter_complex "\
[0:v]scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,setsar=1[bg];\
[bg][2:v]overlay=0:0:eof_action=pass[v1];\
[v1][1:v]overlay=0:0:enable='gte(t,1.0)'[v2]" \
  -map "[v2]" -t "$DUR" -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p "$OUT"
rm -rf "$TMP"
