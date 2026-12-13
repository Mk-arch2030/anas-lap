#!/usr/bin/env bash
# Triptych: three vertical strips of the same frame, pale gaps between them,
# the middle strip desaturated and lifted. Effect holds for the whole clip.
#   ./effect.sh IN.jpg OUT.mp4 [SECONDS]
set -euo pipefail
IN="$1"; OUT="$2"; DUR="${3:-3}"
ffmpeg -hide_banner -v error -y -loop 1 -framerate 30 -t "$DUR" -i "$IN" \
  -f lavfi -i "color=c=0xEDEDED:s=720x1280:d=$DUR" \
  -filter_complex "\
[0:v]scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,setsar=1,split=3[a][b][c];\
[a]crop=232:1280:0:0[s1];\
[b]crop=232:1280:244:0,hue=s=0.30,eq=brightness=0.04[s2];\
[c]crop=232:1280:488:0[s3];\
[1:v][s1]overlay=0:0[p1];[p1][s2]overlay=244:-18[p2];[p2][s3]overlay=488:0" \
  -t "$DUR" -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p "$OUT"
