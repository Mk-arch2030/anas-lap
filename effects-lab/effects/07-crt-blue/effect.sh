#!/usr/bin/env bash
# Blue CRT closing look: blue push, scanlines, darkened edges, slow fade down.
#   ./effect.sh IN.jpg OUT.mp4 [SECONDS]
set -euo pipefail
IN="$1"; OUT="$2"; DUR="${3:-3}"
ffmpeg -hide_banner -v error -y -loop 1 -framerate 30 -t "$DUR" -i "$IN" \
  -vf "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,setsar=1,\
colorbalance=bs=0.45:bm=0.30:bh=0.18:rs=-0.18,\
eq=saturation=1.35:contrast=1.10,\
drawgrid=w=iw:h=3:t=1:c=black@0.22,\
vignette=PI/4,\
fade=t=out:st=$(python3 -c "print(max($DUR-0.9,0))"):d=0.9:color=0x001428" \
  -t "$DUR" -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p "$OUT"
