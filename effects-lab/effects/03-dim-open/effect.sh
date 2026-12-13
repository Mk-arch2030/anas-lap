#!/usr/bin/env bash
# Opening: the shot starts almost black and brightens back to normal over ~0.55s.
#   ./effect.sh IN.jpg OUT.mp4 [SECONDS]
set -euo pipefail
IN="$1"; OUT="$2"; DUR="${3:-3}"
ffmpeg -hide_banner -v error -y -loop 1 -framerate 30 -t "$DUR" -i "$IN" \
  -vf "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,setsar=1,fade=t=in:st=0:d=0.55:color=black" \
  -t "$DUR" -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p "$OUT"
