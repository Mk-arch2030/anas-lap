#!/usr/bin/env bash
# Cyan wash: a bright cyan bloom sweeps the frame just before a cut.
#   ./effect.sh IN.jpg OUT.mp4 [AT] [SECONDS]
set -euo pipefail
IN="$1"; OUT="$2"; AT="${3:-1.6}"; DUR="${4:-3}"
ffmpeg -hide_banner -v error -y \
  -loop 1 -framerate 30 -t "$DUR" -i "$IN" \
  -f lavfi -i "color=c=0x00E5FF:s=720x1280:d=$DUR" \
  -filter_complex "\
[0:v]scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,setsar=1[bg];\
[1:v]format=rgba,fade=t=in:st=$AT:d=0.10:alpha=1,fade=t=out:st=$(python3 -c "print($AT+0.10)"):d=0.30:alpha=1[cw];\
[bg][cw]overlay=0:0:eof_action=pass" \
  -t "$DUR" -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p "$OUT"
