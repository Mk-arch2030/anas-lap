#!/usr/bin/env bash
# Per-shot colour grades, the three used in the cut.
#   ./effect.sh warm|cool|bleach IN.jpg OUT.mp4 [SECONDS]
set -euo pipefail
MODE="$1"; IN="$2"; OUT="$3"; DUR="${4:-3}"
case "$MODE" in
  warm)   G="colorbalance=rs=0.25:rm=0.15:bs=-0.20:bm=-0.10,eq=saturation=1.18:brightness=0.03" ;;
  cool)   G="colorbalance=bs=0.30:bm=0.20:bh=0.10:rs=-0.15,eq=saturation=1.20" ;;
  bleach) G="hue=s=0.35,eq=contrast=1.08:brightness=0.02" ;;
  *) echo "mode: warm|cool|bleach" >&2; exit 2 ;;
esac
ffmpeg -hide_banner -v error -y -loop 1 -framerate 30 -t "$DUR" -i "$IN" \
  -vf "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,setsar=1,$G" \
  -t "$DUR" -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p "$OUT"
